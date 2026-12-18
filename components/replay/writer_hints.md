# Do retrieval hints repay their writing cost?

Start with existing fields. In this invented lookup exercise, adding the file
stem to summary search recovered five additional targets without changing a
save. Neither annotation paid for itself at 250 input tokens per avoided
recovery when charged a fresh instruction on every save. This is a sensitivity
calculation. Actual savings per verified task remain unknown.

## What was counted

The author wrote [16 saves](writer_saves.csv) with aliases and elaborations
before writing [28 queries](writer_queries.csv). The same author knew both
sides. This is an exposed diagnostic, with no independent blinding or live
agent runs. Twelve records have two positive queries each. Four never serve
as targets but incur the full write cost. Four further queries have no
supporting record (key `-`).

Index one document per save with SQLite FTS5 Porter. Combine query words
with OR and take the first BM25 match. Defer on no match or a top tie.
Index summaries alone, then add the already supplied filename stem with
underscores split, then also add aliases or aliases plus explanatory prose.
Only references leave the index. A first choice is a suggestion. Never
treat hint text as evidence. For example, the weekend reminder hint implies
a business-day rule that the original record does not establish.

| Index | Hits / 24 | Wrong on supported / 24 | Misses / 24 | Wrong on unsupported / 4 |
|---|---:|---:|---:|---:|
| Summary | 10 | 2 | 12 | 4 |
| Existing fields | 15 | 1 | 8 | 4 |
| Short, cap 25 | 18 | 4 | 2 | 3 |
| Detailed, cap 100 | 23 | 1 | 0 | 3 |

Short hints attracted false matches. For example, “logout other devices”
selected the inactivity timer. Even the detailed arm mapped “fake
notification” to deduplication instead of authentication. Every arm
suggested a record for “download checksum” despite the missing evidence.

## Save overhead

Count each compact JSON payload with and without the extra field using
o200k_base, including the field name and punctuation. The base payloads
total 330 tokens. Count the literal additional instruction separately
once per save. These are tokenizer counts for constructed strings. A real
tool call can have different serialization, schema, cache, reasoning and
retry costs. The caps apply to each output delta, not the instructions.

| Index | Extra output total | Mean / peak per save | Extra instruction per save | Extra hits vs fields |
|---|---:|---:|---:|---:|
| Existing fields | 0 | 0 / 0 | 0 | 0 |
| Short | 119 | 7.44 / 9 | 16 | 3 |
| Detailed | 395 | 24.69 / 27 | 22 | 8 |

Assume one output token costs five input tokens. Charge every write and
credit only additional correct supported choices over existing fields.
Assume an ideal verifier catches every wrong suggestion and a fallback
recovers every failure at the same cost. Give no credit for correct
deferrals. Hold common costs fixed. The recovery amounts below are
hypothetical input equivalents. Positive deltas mean extra expense.

| Index | Write cost | Net at 100 | Net at 250 | Net at 500 | Break-even per extra hit |
|---|---:|---:|---:|---:|---:|
| Short | 851 | +551 | +101 | −649 | 283.7 |
| Detailed | 2,327 | +1,527 | +327 | −1,673 | 290.9 |

Instruction delivery matters. At 250, charging the instruction just once
across all 16 saves changes the deltas to −139 and −3 respectively.
Actual reuse can also reverse the result. Doubling identical reads while
keeping writes fixed doubles the recovery credit. Fewer reads shrink it.
The model omits local compute and downstream damage from undetected errors.

## Reproduction and next check

Run from the root in an environment with Python 3.11+, SQLite FTS5 and
tiktoken 0.14.0 for the report. The first tokenizer load may fetch the
public vocabulary. Tests use only the standard library.

```sh
python3 -IB components/replay/writer_hints.py
python3 -IB -m unittest discover -s components/replay
```

No changes to capture, training, product ranking or live records are
required. Before adopting additional fields, compare against the actual
index and a local-only enrichment pass on independent cases. Measure
incremental instructions, output, retries, verification, fallback and
reuse per verified task. Keep unsupported choices separate from misses.
