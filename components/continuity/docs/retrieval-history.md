# Stage D local history protocol

Frozen after aggregate feasibility counts, before scoring. This study uses
only this checkout's session-linked checkpoint fields from 2026-12-15
00:00 through 2026-12-18 03:00 UTC, end exclusive. The window starts at
the [previous replay](retrieval-replay.md) cutoff. Exclude this study's
task. Keep the existing sensitive-pattern exclusions, read-only snapshot,
memory-only evidence and aggregate retention. No prompts, transcripts,
other projects, exports, training, writes to history or external inference.

## Cases

First count eligible cross-session continuations using the previous replay
criteria, with all three checkpoints in the fresh window. Leave this outcome
unmeasured if none qualify. Independently evaluate direct parent-to-child
recovery at the instant just after each eligible child was recorded. This
second test measures discovery of a newly saved update from an older clue.
It cannot establish which task a user really intended to resume.

Use all explicit same-task pairs with strictly increasing creation times and
both records eligible. Group results by proxy type. Use the two longest
distinct title words from the parent, and separately two next-action words
excluding the title vocabulary, per the earlier replay. Skip queries with
fewer than two terms. Freeze queries and exact child labels in memory
before starting workers. Remove the parent from all lookup paths including
statistics, embeddings, and task resolution. Include only the child and
strictly earlier records. Rebuild every index at each cutoff. No later
corpus statistics, vector batches or task heads. The child is always the
newest in this diagnostic, so avoid global recency ordering.

## Locked methods

Compare full Porter OR retrieval, action-weighted Porter with task resolution,
MiniLM and Nomic scoped passage retrieval, and field-aware reciprocal rank
fusion of weighted Porter and MiniLM. Use a fourfold action weight from
the [field study](retrieval-routing.md), rank constant 60, and one CPU
thread. Score separately with and without an explicit task. The latter
removes the scope advantage. Apply scope equally across arms. Use real title,
summary and next-action fields as passage boundaries. Split oversized
fields at 192 content tokens with 48 overlap. Keep the maximum passage
score per parent record. For the linked arm resolve each hit to the newest
visible record of its own task before ranking distinct tasks. Ties defer.

Record raw candidates at 20, top five after routing, packed and first
packed recovery. Use the historical 8,192-byte whole-record packer on
the top five with same-length local handles. Count an answer only if
the packet's first hit is unambiguous across the full matched task set.
Count unsupported choices against the exact label and report deferrals.
This conservative rule measures checkpoint selection, not answer quality.
Compare paired gains and losses against full Porter. Report bytes, worker
memory, index payload, CPU and latency. Keep defaults unchanged on critical
errors or inadequate evidence. No paid or end-to-end replay.
