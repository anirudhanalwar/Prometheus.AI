"""Fine-tune Qwen2.5-1.5B-Instruct on cricket ball-by-ball commentary with QLoRA
(4-bit + LoRA adapters, via Unsloth). Run on Kaggle (free GPU, T4 x2 or P100).

Expects train_clean.jsonl / val_clean.jsonl / test_clean.jsonl (see
../../datas/commentary-dataset/ for how that dataset was built) attached to the
notebook as a Kaggle Dataset via "Add Input". Needs Settings -> Accelerator -> GPU,
Settings -> Internet -> On (to pull the base model and pip packages).

Actual run result (2026-11-02, single T4, Qwen2.5-1.5B-Instruct-bnb-4bit):
66,479 train / 7,432 val / 8,419 test rows, 2 epochs, 8,310 steps, ~7h7m.
Final train_loss 0.5354, eval_loss 0.4916. LoRA adapter: 18,464,768 trainable
params (1.18% of the 1.56B base). See training_run_results.md for the full
metrics and the grounding-check result (whether the model actually uses the
batsman/bowler names it's given, rather than defaulting to frequent training
names).
"""

# pip install -U pip
# pip install "unsloth[kaggle] @ git+https://github.com/unslothai/unsloth.git" || pip install unsloth
# pip install -U trl peft accelerate bitsandbytes datasets

import glob
import os
import random
import re

import torch
from datasets import load_dataset
from unsloth import FastLanguageModel
from trl import SFTConfig, SFTTrainer

# --- locate the dataset -----------------------------------------------------
# Kaggle mounts an attached dataset at different paths depending on how it was
# added (/kaggle/input/<slug> vs /kaggle/input/datasets/<owner>/<slug>) -
# search recursively instead of hardcoding either.
candidates = glob.glob("/kaggle/input/**/train_clean.jsonl", recursive=True)
assert candidates, (
    "No train_clean.jsonl found under /kaggle/input - attach the cricket "
    "commentary dataset to this notebook via 'Add Input' first."
)
TRAIN_PATH = candidates[0]
DATA_DIR = os.path.dirname(TRAIN_PATH)
VAL_PATH = os.path.join(DATA_DIR, "val_clean.jsonl")
TEST_PATH = os.path.join(DATA_DIR, "test_clean.jsonl")
assert os.path.exists(VAL_PATH), f"val_clean.jsonl not found next to {TRAIN_PATH}"
assert os.path.exists(TEST_PATH), f"test_clean.jsonl not found next to {TRAIN_PATH}"

MODEL_NAME = "unsloth/Qwen2.5-1.5B-Instruct-bnb-4bit"  # ungated, fits easily in a T4 in 4-bit
# Alternatives: "unsloth/Phi-3.5-mini-instruct-bnb-4bit" (3.8B, ungated, MIT);
# "unsloth/Llama-3.2-3B-Instruct-bnb-4bit" (gated - needs an HF token).
MAX_SEQ_LEN = 512
OUTPUT_DIR = "/kaggle/working/outputs"
ADAPTER_DIR = "/kaggle/working/lora_adapter"

# --- load base model + attach LoRA adapters ---------------------------------
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=MODEL_NAME,
    max_seq_length=MAX_SEQ_LEN,
    dtype=None,  # auto picks bf16/fp16 for the GPU
    load_in_4bit=True,
)

model = FastLanguageModel.get_peft_model(
    model,
    r=16,
    target_modules=[
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj",
    ],
    lora_alpha=16,
    lora_dropout=0.0,
    # bias="none" keeps peak VRAM low by recomputing activations during
    # backward instead of storing them - not strictly required on a 16GB T4
    # with a 1.5B 4-bit model, but the safe default; only disable if
    # nvidia-smi confirms a few GB of spare headroom for extra speed.
    bias="none",
    use_gradient_checkpointing="unsloth",
    random_state=3407,
)

# --- format the data ---------------------------------------------------------
# Rows are {instruction, input, output}: system = instruction, user = input
# (the structured fields), assistant = output (the commentary). This keeps the
# model grounded on the given fields instead of inventing names - the exact
# fix the dataset cleaning (see ../../datas/commentary-dataset/) was for.
raw = load_dataset(
    "json",
    data_files={"train": TRAIN_PATH, "val": VAL_PATH, "test": TEST_PATH},
)


def to_chat_text(example):
    messages = [
        {"role": "system", "content": example["instruction"]},
        {"role": "user", "content": example["input"]},
        {"role": "assistant", "content": example["output"]},
    ]
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    return {"text": text}


train_ds = raw["train"].map(to_chat_text, remove_columns=raw["train"].column_names)
val_ds = raw["val"].map(to_chat_text, remove_columns=raw["val"].column_names)

# --- train --------------------------------------------------------------------
args = SFTConfig(
    output_dir=OUTPUT_DIR,
    per_device_train_batch_size=8,
    gradient_accumulation_steps=2,
    num_train_epochs=2,  # cut from 3: 3 epochs took ~7.5h on a T4 for marginal
    # quality gain past epoch 2-3 at this dataset size (overfitting ceiling).
    learning_rate=2e-4,
    lr_scheduler_type="cosine",
    warmup_ratio=0.03,
    weight_decay=0.01,
    logging_steps=20,
    eval_strategy="steps",
    eval_steps=300,
    save_strategy="steps",
    save_steps=300,
    save_total_limit=3,
    load_best_model_at_end=True,
    metric_for_best_model="eval_loss",
    greater_is_better=False,
    bf16=torch.cuda.is_bf16_supported(),
    fp16=not torch.cuda.is_bf16_supported(),
    max_length=MAX_SEQ_LEN,
    # completion_only_loss masks the system+input tokens out of the loss -
    # without it, SFTTrainer wastes gradient signal memorizing the fixed
    # boilerplate prompt (identical across all ~66k rows) instead of
    # concentrating on the assistant's commentary tokens.
    completion_only_loss=True,
    packing=False,
    report_to="none",
)

trainer = SFTTrainer(
    model=model,
    processing_class=tokenizer,
    train_dataset=train_ds,
    eval_dataset=val_ds,
    args=args,
)

trainer_stats = trainer.train()
print(trainer_stats)

# --- save the adapter ---------------------------------------------------------
# Only the LoRA adapter (tens of MB), not the merged base model.
model.save_pretrained(ADAPTER_DIR)
tokenizer.save_pretrained(ADAPTER_DIR)
print("Saved adapter to", ADAPTER_DIR)

# Optional: also save a merged, standalone 16-bit model (bigger, no PEFT needed at inference)
# model.save_pretrained_merged("/kaggle/working/merged_model", tokenizer, save_method="merged_16bit")

# --- sanity check: does it stay grounded on the input fields? ----------------
# Feed the same shot context, swap only the batsman name, confirm the output
# actually uses the given name rather than a frequent training name (e.g. Kohli).
FastLanguageModel.for_inference(model)


def generate(instruction, input_text, max_new_tokens=80):
    messages = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": input_text},
    ]
    inputs = tokenizer.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True, return_tensors="pt"
    ).to(model.device)
    out = model.generate(
        input_ids=inputs, max_new_tokens=max_new_tokens, do_sample=True, temperature=0.7, top_p=0.9
    )
    return tokenizer.decode(out[0][inputs.shape[-1]:], skip_special_tokens=True)


instr = raw["test"][0]["instruction"]
base_input = (
    "batting team is India bowling team is Australia total runs on delivery is 4 "
    "bowler name is {bowler} batsman name is {batsman} dismissal is False dismissal type is none"
)
for batsman in ["Virat Kohli", "Ramkumar", "Shubman Gill"]:
    inp = base_input.format(bowler="Pat Cummins", batsman=batsman)
    print(f"--- batsman={batsman} ---")
    print(generate(instr, inp))
    print()

# --- full grounding check on a held-out sample --------------------------------
# Same name-match measurement used on the raw dataset (~38%), re-run post-finetune
# for a comparable before/after number.


def batsman_in_output(batsman, output_text):
    last = batsman.split()[-1]
    return last in output_text or batsman in output_text


random.seed(0)
SAMPLE_SIZE = 200
sample_idx = random.sample(range(len(raw["test"])), min(SAMPLE_SIZE, len(raw["test"])))

matches = 0
checked = 0
for i in sample_idx:
    ex = raw["test"][i]
    bm = re.search(r"batsman name is (.*?) dismissal is", ex["input"])
    if not bm:
        continue
    batsman = bm.group(1).strip()
    out = generate(ex["instruction"], ex["input"], max_new_tokens=80)
    checked += 1
    if batsman_in_output(batsman, out):
        matches += 1

rate = 100 * matches / checked if checked else 0.0
print(f"Name-grounding match rate on {checked} test rows: {rate:.1f}%")
print("Raw dataset rate was ~38%. At/above that, with no DIFFERENT specific player ever named, is the target.")
