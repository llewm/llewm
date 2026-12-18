# Which records can a task lookup reach?

Start with exact task links. Then offer checkpoint citations and matching commit
keys as labeled leads. In this checkout that expands narrative coverage from
179 to 284 of 371 tasks. **Do not backfill owners.** Even with a direct link,
27 narratives have a nonempty candidate set entirely outside their linked tasks.
A later review can cite another task's work correctly.

Run `python3 -IB components/replay/relationships.py` from the Git root.
The script uses one read-only transaction on the single-project checkout
database, including historical revisions and corrections. It emits counts only.
Results below precede this report's narrative on 2026-12-18 UTC at Git
`1f60a0dc`. Git does not freeze memory. The installed CLI was `aff02c4e`.

## Counting rules

The task universe is the distinct non-null checkpoint task IDs. The legacy
tasks table was empty. Direct means a matching task ID on a checkpoint,
item or plan revision, a task anchor on a narrative or a decision link
of any relation to a task. Shared counts multiple matching direct IDs.
Two narratives and one decision reference task IDs outside the universe.
An absent checkpoint here says nothing about another installation.

Reverse counts exact evidence references from task-bearing checkpoints.
Via follows a predecessor, checkpoint anchor, decision checkpoint link or
item checkpoint origin to its task, or joins a narrative or decision commit
key to a checkpoint's 40-character commit evidence key. No prefix guessing,
Git verification, session inference, transitive closure or latest-revision
substitution. Of 4,387 evidence entries including taskless sources, 2,304
matched exact record keys, 730 had commit key shape and 1,353 were outside
this parser, including paths, other namespaces and short forms. These are
occurrences, not distinct edges. A claim ref is distinct from its narrative.

| Unit | Total | Direct | Shared | Reverse | Via | One | Many | None | Disjoint | Tasks direct → union |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Checkpoint | 1407 | 1285 | 0 | 89 | 740 | 1 | 0 | 121 | 34 | 371 → 371 |
| Narrative | 1524 | 912 | 9 | 879 | 576 | 311 | 34 | 267 | 27 | 179 → 284 |
| Decision | 282 | 200 | 3 | 259 | 48 | 59 | 10 | 13 | 12 | 86 → 131 |
| Work item | 130 | 74 | 0 | 59 | 12 | 16 | 5 | 35 | 10 | 32 → 64 |
| Plan revision | 510 | 443 | 0 | 237 | 0 | 7 | 0 | 60 | 20 | 34 → 60 |
| Procedure revision | 34 | 0 | 0 | 16 | 0 | 14 | 2 | 18 | 0 | 0 → 12 |
| Resource revision | 81 | 0 | 0 | 25 | 0 | 18 | 7 | 56 | 0 | 0 → 21 |
| Resource note | 114 | 0 | 0 | 1 | 0 | 1 | 0 | 113 | 0 | 0 → 1 |

Direct + One + Many + None = Total. The last three partition records without
a resolved direct link by distinct candidate count. Reverse and Via overlap.
Disjoint requires both a resolved direct set and a nonempty, entirely
different candidate set. All 740 predecessor joins agreed on task. A
cross-task evidence citation has different meaning from a broken predecessor.
For narratives without direct links, 82 relied solely on reverse references,
223 solely on Via and 40 had both. For decisions the split was 61, 1 and 7.
These measure possible discovery, with no relevance or correctness labels.

## Index and discovery boundaries

* The Porter FTS5 title/body index had exactly one row per expected ref
  across 6,612 claims, 1,407 checkpoints, 282 decisions, 130 items,
  34 procedures and 195 resources including notes. No missing or extra keys.
  This checks identity only. Repeated exact text beyond the first occurrence
  included 52 claim bodies, two checkpoint summaries, two decision titles
  and zero item titles. Preserve ordinal, author and correction chain.
* To explain a change, search by project, family, kind, time, topic,
  source URL, state or words, then expand exact refs. History's linked
  predicate covers anchor targets, decision targets and claim citations
  (see [service.go](../continuity/internal/history/service.go)). It cannot
  invert checkpoint evidence. Prefer typed targets. Defaults can hide
  superseded evidence. File anchors (7,651 on 955 narratives) describe
  past bytes. Verify a path and symbol against the requested checkout.
* To resume or verify, read the task tip, predecessor and lineage, then
  actions and latest transitions (1,031 actions, 2,608 transitions).
  Checkpoint task/session/time and predecessor indexes support this.
  Context heads, branches, reviews and action reasons are separate from
  the text search result. No session ID was present on the 122 taskless
  checkpoints. Runtime events, invocation and usage records support
  attribution and measurement. They cannot supply missing intent.
* To plan or assess impact, follow item origin indexes, dispositions, tags
  and links, plan revisions, dependencies and roadmap bindings. There were
  84 active binding rows across 65 tasks. Topic aliases, topic target indexes,
  roadmap file bindings and node links broaden discovery. Shared roadmap
  membership alone establishes no task relationship. Plans, releases,
  review watermarks and action transitions lack standalone History rows.
* To compare or investigate, expand both sides of a correction and inspect
  fork resolutions. Keep explicit opposition separate from disagreement
  inferred from text. For operational questions use exact procedure and
  resource revisions, notes, pins and grant state. Six procedures and seven
  resources account for 115 revisions. Independent reuse is expected.
  Commit authorship and amendments, contract hashes, leases, presence,
  coverage, sync receipts, portable envelopes and archive/index metadata
  concern provenance or local state. They are outside the task-link counts.

## Prior controls and next test

The [mixed resume control](../continuity/docs/retrieval-resume.md) needed
six scripted reads and 10,619 output bytes for five checks, including an
item disposition and an unresolved conflict. The [early checkpoint study](../continuity/docs/retrieval-history.md)
had no eligible cross-session chains. The [later replay](history_enrichment.md)
recovered 54/338 directly and 214/338 after task routing, rising to 219
with symbols. Removing the largest task tied both routed methods at 82/168.
These newest-target proxies cannot establish safe automatic selection.

Test a bounded task view first. Keep exact evidence and relationship type,
show conflicting paths, and fetch independent records on demand. Measure
wrong links and omissions before adding persisted fields. No live captures,
model runs, token savings or independently verified task outcomes here.
