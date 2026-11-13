# AI Cricket Storyteller – Burger Agent Architecture

The architecture we discussed consists of three primary AI agents (the Burger layers) followed by a Text-to-Speech engine. Each layer has a specific responsibility.

# Burger Architecture

END-TO-END CRICKET STORY GENERATION PIPELINE

AGENT 1 – TOP BUN

Existing LLM

## Match Understanding Agent

Responsibility: Understand the entire match from beginning to end.

- Receives complete ball-by-ball commentary and match data.
- Identifies important events, wickets and partnerships.
- Understands momentum shifts and turning points.
- Creates a chronological, structured match-event representation.

Output: Structured Match Event Ledger (JSON)

Structured match events

AGENT 2 – CENTRE PATTY

Your Fine-tuned SLM

## Cricket Storytelling Agent

Responsibility: Transform match events into an engaging cricket story.

- Fine-tuned on cricket event-to-narrative examples.
- Creates cinematic storytelling.
- Builds suspense around important wickets.
- Highlights individual performances.
- Maintains chronological continuity.
- Produces a complete match narrative.

Output: Generated Cricket Story

Generated narrative + original match evidence

AGENT 3 – BOTTOM BUN

Verification LLM + Python

## Fact Verification Agent

Responsibility: Ensure that the generated story is factually correct.

- Compares the story against the original match data.
- Verifies runs, wickets, overs and player names.
- Detects fabricated events and incorrect attributions.
- Corrects factual inconsistencies.
- Preserves the storytelling quality while correcting errors.

Output: Factually Verified Cricket Story

FINAL LAYER

Audio Engine

## Text-to-Speech Engine

- Converts the verified narrative into speech.
- Allows users to listen to the entire match story.
- Can support different narration voices and playback speeds.

## 1. Agent responsibilities at a glance

| Layer       | Model          | Main job             |
| ----------- | -------------- | -------------------- |
| Top bun     | Existing LLM   | Match understanding  |
| Patty       | Fine-tuned SLM | Narrative generation |
| Bottom bun  | LLM + Python   | Factual verification |
| Final layer | TTS            | Audio generation     |

## 2. Data flow

```
Raw Ball-by-Ball Match Data
          |
          v
   TOP BUN (LLM)
   Match Understanding
          |
          v
 Structured Event Ledger
          |
          v
   CENTRE PATTY (SLM)
   Story Generation
          |
          v
    Generated Story
          |
          v
   BOTTOM BUN (LLM)
   Fact Verification
          ^
          |
 Original Match Evidence
          |
          v
   Verified Story
          |
          v
       TTS Model
          |
          v
   Audio Storytelling
```

## 3. Supporting infrastructure

These aren't additional agents; they are supporting components.

| Component         | Technology           |
| ----------------- | -------------------- |
| Match data        | Cricsheet            |
| Event extraction  | Python               |
| Model training    | Hugging Face + QLoRA |
| Local inference   | Ollama               |
| Backend           | FastAPI              |
| Database          | PostgreSQL / SQLite  |
| Frontend          | React                |
| Speech generation | Piper / Coqui TTS    |

## 4. Important architectural principle

Maintain the original ball-by-ball match data as an immutable source of truth.

All three agents should work with evidence derived from that source. The bottom bun should be able to inspect the original data independently, rather than trusting only the top bun's interpretation.

This prevents an error in the first agent from propagating through the entire system.

## 5. Your research contribution

The central research idea is:

A multi-stage, domain-specialized language-model architecture for generating engaging, factually grounded cricket match narratives through structured match understanding, SLM-based storytelling and independent factual verification.

The important experimental comparison will be whether this architecture offers measurable improvements over a single general-purpose LLM with a storytelling system prompt.

That's the complete architecture we discussed.
