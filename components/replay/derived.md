# Disposable retrieval indexes

From the checkout root run `python3 -IB components/replay/derived.py`.
Use a trusted full checkout and the matching single-project database.
Only aggregates leave the process. The source transaction is read-only.
No database copies, sidecar files, raw patches or model weights are required.
Keep the in-memory structures private. Names and evidence keys can be sensitive.

Keep existing History FTS for prose. The extra SQLite tables pair a Porter
index over path stems and split names with forward and reverse exact edges.
Source keys distinguish checkpoint fields, citation strings, anchor ordinals,
decision relations and Git hashes. Expand canonical records for authority,
revision, disposition and time. The graph is a discovery aid. A correction
points to its predecessor. Retain all incoming corrections and require review
of competing successors. Absence of a correction edge cannot prove existence.

## Rebuild at ef32b69

One run on this machine took 2.105 seconds to extract and 0.150 seconds
to build. A full refresh is the only update strategy tested. SQLite allocated
15,634,432 bytes including indexes, excluding the Python cache and source.
Reversing input order produced identical edge and lexical rows. This tests
logical drift within one snapshot. Rerun after changing HEAD or memory.

Of 986 distinct checkpoint and commit-string pairs, 511 resolved to 252
reachable commits across 437 checkpoints, 473 had no match under HEAD
and two were malformed. Require a unique hexadecimal prefix of 7–40
characters and commit time no later than checkpoint time. Local availability
and timestamps cannot establish historical visibility. The fixture emitted
one valid link and zero links for four negative cases (ambiguous, absent,
malformed, future). No general false-positive rate follows from that fixture.

| Facet | Rows | Checkpoints |
|---|---:|---:|
| Path stem | 7227 | 427 |
| Go or Python function clue | 11946 | 400 |
| Test name clue | 878 | 140 |
| Component | 506 | 424 |
| Split word | 13660 | 402 |

The [earlier extractor](history_enrichment.py) recognizes patch headers,
added declarations and hunk context. Stems lose extensions. A matching name
can occur in examples or context. No claim that a test ran or a symbol
changed is warranted. Verify current code before reuse.

The graph also retained 740 predecessor edges and 24 corrections to 23
distinct records. Among 647 distinct checkpoint/narrative pairs sharing a
resolved commit with task IDs on both ends, 548 shared a task. Treating the
join as same-task would contradict explicit labels in **99/647** cases.
This includes historical revisions and legitimate reuse. Never assign
ownership or drop corrections on the strength of a commit match.
