# Local checkpoint recovery replay

**A matching older checkpoint is a useful route to the current handoff.**
When the older record remained searchable, keyword lookup followed by
resolving each matched task to its latest visible checkpoint recovered
all 15 recorded predecessors. When the record used to form the query was
hidden, coverage fell to 13/15 for title words and 4/15 for action words.
The best result on the latter test was 6/15. Keep the existing defaults.
The evidence supports testing task-aware lookup, with ambiguity checks,
before training or adopting a model.

## Aggregate findings

Each cell counts targets ranked first / included within 8,192 bytes / in
the candidate list, out of 15. Each row uses the same tasks. The last two
columns use the more stringent check that removes the query source from
the index for keyword search and excludes it before selecting the top 20
semantic matches. The model encodings stay fixed. The source cannot be
returned by either method or by task resolution.

| Method | Title | Action | Title, source hidden | Action, source hidden |
|---|---:|---:|---:|---:|
| Keyword | 3/13/13 | 2/3/3 | 6/13/13 | 3/3/3 |
| Semantic | 4/11/12 | 0/4/4 | 5/11/12 | 0/3/4 |
| Union | 3/13/14 | 1/4/6 | 7/13/14 | 1/4/6 |
| Rerank | 7/14/14 | 0/5/6 | 8/14/14 | 0/5/6 |
| Keyword + latest | 13/15/15 | 8/15/15 | 11/13/13 | 3/4/4 |
| Semantic + latest | 9/13/14 | 0/5/6 | 7/13/14 | 0/4/5 |
| Union + latest | 12/15/15 | 5/14/15 | 11/14/14 | 1/6/7 |
| Rerank + latest | 15/15/15 | 2/13/15 | 14/14/14 | 0/6/7 |

The latest variant preserves the order in which distinct tasks first
appear, replacing each hit with the newest eligible record for that hit's
task before packing. It never receives the desired task ID. This can add
a record missing from the initial candidates. The recorded predecessor
was the newest eligible checkpoint of its task in **every** case. This
favors the variant by construction of this sample. It says little about
branched work, intentional rollback or historical questions. Use explicit
task identity where available. Never silently select between plausible tasks.

On title queries with the source hidden, keyword + latest used 21,799
bytes in total across 15 cases. Rerank + latest used 113,856 bytes and
recovered one additional target. On the hidden action test, even the
combined methods with task resolution missed eight targets before packing.
One more target was lost during packing. Reranking did not improve final
coverage over fusion on those queries. Repeated titles and the two-term
query design make this a weak basis for predicting gains on natural requests.

### Equal input check

For a final sensitivity check, the source stayed hidden and every method
ranked only the first 200 characters per record. Packing still used the
whole record. With latest-task resolution, keyword search retained 13
title targets, semantic retained 13, and both combined methods retained 14.
On action words, keyword coverage dropped from 4 to **0**. Semantic
retained 4 and both combinations fell from 6 to 4. None ranked the
action target first. The title result held up but action retrieval depended
on how much evidence each method could see. Test explicit next-action
fields and full-record chunking before drawing conclusions about models.

## Scope and method

The user approved a local read-only Llewm replay. The input was restricted
to project-owned checkpoint fields in this checkout and matching session
metadata, from 2026-10-14 inclusive through 2026-12-15 exclusive, UTC.
No prompts, transcripts, event bodies, credentials from the environment,
private reviewer answers or other projects are inputs. The script skips
records matching sensitive patterns, including paths, network addresses,
credential terms and long opaque strings. This heuristic can miss sensitive
content and can exclude useful records. Raw records and derived indexes
stay in process memory. Only aggregates are reported. No training or
external inference took place.

The snapshot had 604 session-linked checkpoints with task IDs in scope.
303 passed filtering. The replay selects one earliest eligible cross-session
continuation per task. Its explicit predecessor is the evaluation target.
That predecessor must itself link to an earlier checkpoint of the same
task. Both older records must predate the new session and survive filtering.
Session start is the strict cutoff. Later links supply labels only. At each
cutoff 12–296 eligible checkpoints were visible. Visibility uses recorded
creation time, so delayed imports, clock skew and prior local availability
cannot be reconstructed exactly.

Actual search text was unavailable in the tool-call metadata. The query
uses the two longest distinct eligible words from the earlier checkpoint's
title. In 13 cases its title matched the target title. An exploratory second
query uses the earlier next action and excludes title words. The hidden
source checks were added after seeing the easy matches. These are paired
sensitivity checks on the same 15 tasks, not four independent samples.
They measure predecessor recovery, not whether an agent chose the right
next action or understood all applicable constraints.

The [four retrieval methods and model hashes](retrieval-ranking.md) are
unchanged. Keyword search indexes full titles, summaries and next actions.
Model input is capped at the first 200 characters of title plus body.
That asymmetric limit can disadvantage semantic retrieval, especially
when the action comes last. Whole evidence records are packed with local
handles matching the reference length, timestamp and authority. The
combined replay process peaked at about 199 MiB. This shared process does
not provide comparable per-method latency or memory measurements.

## Local verification

Run the invented-data tests without opening the project database.

    python3 -IB scripts/retrieval_replay_test.py

For an explicitly authorized replay on this checkout, use the pinned model
directory and Python environment from the ranking study. Run offline from
components/continuity. The database opens read-only and closes before
inference. The command prints aggregate JSON. The original database was
not copied or frozen, so later imports or deletions can change the sample.

    python3 -IB scripts/retrieval_replay.py --local-checkpoints /path/to/model-directory
