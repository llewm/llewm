# Which history belongs in the retrieval test?

Use **2026-10-14 00:00 UTC** as the primary start for this checkout.
Keep earlier records for compatibility and missing-source tests. Report
recent questions against the full eligible candidate pool as well as a
trimmed pool. A new project accumulating older records under a consistent
format is better represented by the first comparison. This is a hypothesis
about other projects, based on one checkout.

Run `python3 -IB components/replay/cohorts.py` from the Git root. This
read-only sensitivity check reuses the [historical protocol](history_enrichment.md)
and [routing methods](traversal.md). End exclusive is 2026-12-18 04:00 UTC.
The aggregate inventory and filtered replay use separate read transactions.
Git reachability is relative to HEAD (fc3e0a1 for this run). Reimports,
backdating and changed Git roots can change results. Only aggregates leave
the process.

## Structure by recording time

The current Git root 0f3acba4 was published October 13 at 14:16:05 UTC.
The existing replay already starts on the following UTC day. Earlier
migrations introduced checkpoint lineage, contexts, branches and commit
authorship. The other boundaries test local application of migration 098
(commit attribution amendments, November 13 10:10:04.010749740 UTC) and
the writer floor reaching 145 (December 10 07:02:38.283 UTC). Intervals
include their lower bound. The latter two cutoffs are exploratory.

| Interval | Checkpoints | Task | Session | Context | Branch | Predecessor | Narratives with task anchor | Decisions with task link | Reachable commit anchors | Indexed once |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Before Oct 14 | 507 | 385 | 90 | 157 | 147 | 210 | 165/619 | 50/97 | 2/565 | 3608/3608 |
| Oct 14 to amendments | 569 | 569 | 543 | 569 | 569 | 418 | 588/691 | 113/126 | 368/368 | 3439/3439 |
| Amendments to floor 145 | 213 | 213 | 202 | 213 | 213 | 59 | 126/138 | 32/50 | 80/81 | 822/822 |
| Floor 145 onward | 110 | 110 | 110 | 110 | 110 | 51 | 31/71 | 5/8 | 61/61 | 403/403 |

Task links here measure presence, including unresolved IDs. Index checks
count exact checkpoint, claim and decision refs in today's History FTS
projection. They cannot reconstruct historical index contents or validate
the wording. Git matches require full keys reachable from HEAD. A missing
key may belong to the private archive. A first checkpoint can legitimately
lack a predecessor. The most recent narrative task-link rate fell even
while Git coverage stayed high. Recency alone does not ensure uniformity.

The local [writer floor](../continuity/internal/database/writer_floor.go)
is a mutable store compatibility threshold. Migration 102 raised it to
protect child plan links. The installed binary reports MCP 146 and writer
145. The available checkpoint, narrative and decision envelopes all used
record schema 1 and format 3. None of these identifies the originating
writer per record. A local migration time cannot date a remote writer.

## Paired replay

Both source and target must fall inside the window. Retain the existing
privacy and session eligibility filters. For each supported question repeat
with the target removed. Each method cell is **hit / wrong / suggested
when absent**. Supported abstentions equal N minus hits and wrong answers.
Each removal series also has N questions. Earlier eligible distractors
remain unless trimmed. The recent windows overlap.

| Window and candidate pool | N | Tasks | Largest task | Cross-session queries | History routed | Git routed | History bounded |
|---|---:|---:|---:|---:|---:|---:|---:|
| Oct 14 onward | 338 | 35 | 170 | 72 | 214/85/274 | 219/83/276 | 93/13/89 |
| Oct 14 to amendments | 242 | 16 | 170 | 54 | 163/53/200 | 168/50/202 | 71/10/69 |
| Amendments onward | 96 | 19 | 26 | 18 | 51/32/74 | 51/33/74 | 22/3/20 |
| Same questions, trimmed | 96 | 19 | 26 | 18 | 53/16/56 | 49/22/57 | 31/4/26 |
| Floor 145 onward | 24 | 8 | 4 | 4 | 12/9/16 | 13/8/16 | 6/0/3 |
| Same questions, trimmed | 24 | 8 | 4 | 4 | 13/4/12 | 13/4/12 | 9/2/9 |

Removing the largest task from the primary question set ties routed
History and Git at 82/168 hits. On the post-amendment set the corresponding
figures are 37/70 and 38/70. The script removes every tie for largest.
Trimming changes the ranking pool and how often the eight-match cap binds.
It can inflate recovery while increasing absent-target suggestions for
bounded routing. Four cross-session queries since floor 145 are too few
to select a strategy. Do not infer a migration effect or a model benefit.

For future projects, choose the first stable availability of the fields
required by the question before scoring. Keep a separate legacy stratum,
report missing and independent evidence, and split by task and session.
A comparison across projects still needs independent outcomes and permitted
data. No production search filter or record deletion follows from this study.
