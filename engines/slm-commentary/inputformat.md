# Input Format — Cricket Commentary SLM (Agent 2 / "Centre Patty")

This documents the exact input shape the fine-tuned SLM (Qwen2.5-1.5B-Instruct + LoRA,
merged and GGUF-quantized, served locally as the Ollama model `cricket-commentator`) needs
to produce good output. See `reference_model_deployment_artifacts` memory for where the
model artifacts live, and `refined-architecture-for-cleanup.md` for how the training data
was built.

## Why the format matters (read this before deviating from it)

This is a 1.5B model with a small LoRA adapter (~18M trainable params, 1.18% of the model).
It was fine-tuned on **one exact, rigid input phrasing, repeated identically across every
single training row** — tens of thousands of examples, never reworded, never reordered. A
LoRA adapter this small does not have the capacity to generalize far outside that exact
pattern: it learned "this specific sentence shape → commentary," not "cricket facts in any
format → commentary."

**Practical consequence**: free-form text, reworded phrasing, a different field order, or
natural-language sentences will produce noticeably worse, more generic, or less grounded
output than the exact template below. Always construct the exact template string in code —
never pass raw/free-form text to the model directly.

## The exact template

```
batting team is {batting_team} bowling team is {bowling_team} total runs on delivery is {runs} bowler name is {bowler} batsman name is {batsman} dismissal is {dismissal} dismissal type is {dismissal_type}
```

One single space-separated sentence, no line breaks, in this exact field order, with this
exact wording for each clause ("batting team is", not "batting side is" or "team batting
is" — the model has only ever seen the former).

### Field reference

| Field | Type | Example values | Notes |
|---|---|---|---|
| `batting_team` | string | `"India"`, `"Thunder Kings"` | Any team name works, including fictional/local-tournament names not seen in training — grounding on names is not the sensitive part, sentence *shape* is. |
| `bowling_team` | string | `"Australia"`, `"Royal Strikers"` | Same as above. |
| `runs` | integer | `0`–`6` | Training data only had 0–6 (standard delivery outcomes). Behavior on values outside this range (e.g. 5, or extras-inflated totals) is untested. |
| `bowler` | string | `"Jasprit Bumrah"`, `"Anirudh"` | First + last name works; single-name-only inputs (e.g. just `"Jaiswal"`) also appeared in training data and work fine. Fictional names work fine *when the model does reference them* — see the grounding findings in `project_finetune_deployed_and_hallucination_findings` memory for how often it actually names the bowler (~10-18% of the time; frequently omitted in favor of pronouns, which is a style gap, not a failure). |
| `batsman` | string | `"Virat Kohli"`, `"Rajesh"` | Same notes as `bowler`. This one gets referenced correctly much more often (~26-31%) than the bowler. |
| `dismissal` | boolean, as the literal word | `True` / `False` | Must be the Python-style capitalized literal `True`/`False` as a bare word in the sentence (matches training data verbatim) — not `true`/`false` lowercase, not `1`/`0`. |
| `dismissal_type` | string | `"none"`, `"bowled"`, `"caught"`, `"lbw"`, `"run out"`, `"stumped"` | Use `"none"` when `dismissal` is `False`. These five dismissal types are the ones validated in testing; other real dismissal types (hit wicket, obstructing the field, etc.) were not present in training data and are untested. |

### Example — six, no wicket
```
batting team is India bowling team is Australia total runs on delivery is 6 bowler name is Rajkumar batsman name is Bumrah dismissal is False dismissal type is none
```

### Example — wicket, caught
```
batting team is Thunder Kings bowling team is Royal Strikers total runs on delivery is 0 bowler name is Vikram batsman name is Akash dismissal is True dismissal type is caught
```

## The system prompt (required alongside the input above)

The model was trained with this exact system/instruction text on every row. Using a
different or missing system prompt is itself an input-format deviation:

```
You are an expert cricket commentator. Provide vivid, accurate, and engaging ball-by-ball commentary for cricket matches. Describe the action with technical precision, including details about bowling technique, batting shots, field placements, and match context. Use appropriate cricket terminology and maintain the exciting, dynamic tone that cricket fans expect. Your commentary should be concise yet descriptive, capturing both the action and the atmosphere of the game.
```

For dismissal deliveries specifically, an extended version of this system prompt (adding an
explicit instruction not to name fielders or mention match results) is used as a partial
mitigation — see `project_finetune_deployed_and_hallucination_findings` memory for how
effective that is (partially — not a full fix).

## How the system prompt + input combine (the chat template)

Training used Qwen's chat template via `tokenizer.apply_chat_template`, which wraps the
system and user turns like this:

```
<|im_start|>system
{system prompt}<|im_end|>
<|im_start|>user
{the templated input string above}<|im_end|>
<|im_start|>assistant
```

**You should never construct this wrapping by hand.** When calling the local Ollama model
(`cricket-commentator`), pass `system` and `prompt` as separate fields in the API request —
Ollama's Modelfile `TEMPLATE` applies the wrapping automatically and correctly:

```python
import requests

resp = requests.post("http://localhost:11434/api/generate", json={
    "model": "cricket-commentator",
    "system": SYSTEM_PROMPT,   # exact text above
    "prompt": build_input(ball),  # exact template above
    "stream": False,
    "options": {"temperature": 0.7, "top_p": 0.9},  # 0.2 for dismissal balls — see mitigation notes
})
commentary = resp.json()["response"]
```

## Open question: missing/null fields

Not yet tested. Some training rows (the parquet source's "bare outcome tag" rows) had entire
clauses structurally absent rather than present-but-null — e.g. no `batting team is ...`
clause at all, rather than `batting team is null`. Based on that precedent, **the safer
default when a field is genuinely unknown is to drop that whole clause from the sentence**,
not to write the literal word `"null"` or `"unknown"` in its place, since the model has never
seen that word in this position. This has not been empirically validated — treat it as a
working assumption until tested.
