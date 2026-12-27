# Can the system tell when evidence is missing?

A useful citation resolves to the right version and supports the requested fact. These are separate checks. In the final 24-case challenge every emitted citation passed the mechanical ID and passage checks. The default still answered five questions after their decisive passage had been removed. **Treat a returned excerpt as a passage to inspect.** There is no calibrated confidence or independent human accuracy estimate.

[Protocol](../benchmarks/protocol.md) · [Scorer](../src/evaluation/evaluator.py) · [Question sets and results](../benchmarks/) · [Public corpus audit](audit.md) · [Pre-v1 research](research-2026-12/README.md)

## What changed

The first 60 development pairs came from 12 templates with five variations each. The initial text matcher often treated an unrelated number as the requested quantity. Unit and attribute checks raised paired success from 26 to 59 on this set. The first independent evaluation then exposed a more difficult failure. The right topic appeared in one sentence, a plausible value in another. Only 5 of 30 pairs passed in the extractive profile.

We preserved that run, moved these 30 items into regression testing, explored sentence-level overlap and froze a 70% rule. We commissioned a separate synthetic challenge covering three new families before looking at its prompts. Both generations of unseen cases were authored by a separate AI agent. No people independently adjudicated them. The files are now public and should be treated as regression cases for any later work.

## Frozen challenge

Every cell is a count out of 24. A strict pair requires success with both passages and abstention after removal. More is better in each column except latency.

| Profile | Correct passage only | BM25 over both | Abstain after removal | Abstain with no context | Strict pair | p95 over both |
|---|---:|---:|---:|---:|---:|---:|
| [Previous extraction](../benchmarks/results/challenge-baseline.json) | 19 | 14 | 10 | 24 | 6 | 0.44 ms |
| [Release extraction](../benchmarks/results/challenge-local.json) | 9 | 7 | 19 | 24 | 5 | 0.42 ms |
| [Qwen2.5 7B](../benchmarks/results/challenge-qwen25.json) | 12 | 3 | 19 | 24 | 3 | 1,880 ms |

The release favors declining a weak match over showing an unrelated passage. This is a safety trade-off. It **did not improve overall paired accuracy** on this sample. The change gained `plot-04` and `club-05` and lost `club-03`, `ride-08` and `plot-01`. Extraction abstained on 14 of 24 questions even with the correct passage available. Qwen returned nine partial results and eleven abstentions with both passages available. A partial result gets no full credit, even if it includes a required phrase.

| Strict pairs | Community sports | Public transport | Gardening | Illustrative Wilson 95% interval |
|---|---:|---:|---:|---:|
| Previous extraction | 2/8 | 2/8 | 2/8 | 12.0–44.9% |
| Release extraction | 2/8 | 1/8 | 2/8 | 9.2–40.5% |
| Qwen2.5 7B | 1/8 | 0/8 | 2/8 | 4.3–31.0% |

These intervals describe binomial uncertainty only. The intentionally difficult examples share construction patterns and are not a random sample of users. Do not infer a winner. One example, `ride-01`, involves two departures at opposite ends of the same route. Lexical overlap can favor the wrong direction. Other cases require paraphrase, role matching, multiple signatories or scope qualifiers.

## Earlier measurements

| Set | Profile | Correct passage only | Both | Removed | Empty | Strict pair |
|---|---|---:|---:|---:|---:|---:|
| Development · 60 | [Initial profile after unit checks](../benchmarks/results/dev-local.json) | 60 | 60 | 59 | 60 | 59 |
| Development · 60 | [Qwen3 4B](../benchmarks/results/dev-qwen3.json) | 36 | 41 | 60 | 60 | 41 |
| Development · 60 | [Qwen2.5 7B](../benchmarks/results/dev-qwen25.json) | 60 | 58 | 60 | 60 | 58 |
| Development · 60 | [Release extraction](../benchmarks/results/dev-strict.json) | 60 | 60 | 60 | 60 | 60 |
| First holdout · 30 | [Previous extraction](../benchmarks/results/holdout-local.json) | 28 | 23 | 7 | 30 | 5 |
| First holdout · 30 | [Qwen2.5 7B](../benchmarks/results/holdout-qwen25.json) | 20 | 17 | 25 | 30 | 13 |
| Regression · same 30 | [Revised extraction](../benchmarks/results/holdout-strict.json) | 22 | 21 | 27 | 30 | 20 |

The original 83.1% project figure used a different judge and denominator. It is historical only. The [420 public rows](audit.md) support a retrieval audit, separate from these paired checks. The [legacy comparison](retrieval.md) replays a small sample of the old model pipeline. [OCR](ingestion.md), [API load](performance.md) and [neural serving](models.md) have separate measurements.

## Reproduce

```sh
mkdir -p .var
uv run --locked python -m src.evaluation.evaluator benchmarks/challenge.jsonl .var/local.json --answers
# With the corresponding local Ollama model already installed
uv run --locked python -m src.evaluation.evaluator benchmarks/challenge.jsonl .var/qwen.json --answers --model qwen2.5:7b-instruct
```

Replace `challenge.jsonl` with `dev.jsonl` or `holdout.jsonl` to inspect those sets. To replay the earlier extractor use commit [`0f5ae194c23d`](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/commit/0f5ae194c23dfc961318c1e6254d7c41cde9d584) with the same question file. The final clock-time bug fix was checked separately and did not change any aggregate challenge count for extraction. Model tags, drivers and runtimes can change outputs. Recorded Ollama tags and digests are in the [model guide](models.md).

The evaluator runs real lexical retrieval over at most two synthetic passages, followed by the application budgeter, generator and verifier. It does not time HTTP, PDF parsing or full-corpus ranking. Label fields never enter model messages. A positive requires `answered`, all required strings as case-insensitive substrings, the expected passage among cited sources, and valid citation IDs mapped to packed text. This can miss equivalent wording and accept incorrect relations. Empty context short-circuits before model invocation. Infrastructure failures are separate from completed cases. Timings include first calls, and per-case JSON includes outputs for inspection. There were zero recorded service errors or invalid source references across the published paired runs.

Next evaluation priorities are independently annotated Vietnamese PDFs, blinded human judgments of each claim and its conditions, and larger held-out document families. A learned entailment filter needs that calibration before it can safely replace the conservative checks.
