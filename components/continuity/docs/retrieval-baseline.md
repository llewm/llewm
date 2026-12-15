# Local retrieval pilot v1 results

The [frozen pilot](benchmarks.md#local-retrieval-pilot-v1) at 6ec06aca
used the installed 192dab67 Linux x86-64 binary on an i5-1240P. Across
seven synthetic tasks, removing duplicate metadata saved 2,136 of 14,915
UTF-8 bytes (14.3%) in search plus expansion. Including bootstrap and
briefs, the saving was 2,136 of 38,019 bytes (5.6%). The projection happens
after expansion and saves no calls or transport bytes. No product change
or ranking recommendation follows from these small inputs.

## One lookup per task

Each lookup includes a full bootstrap, broad current history search from
the Unix epoch with default limits, one batched exact expansion and one
exact brief per checkpoint. Both representations share the same calls.
The first column of references gives everything expanded. Each bootstrap
also included 1,952 bytes of built-in guidance. State counts the rest of
bootstrap Markdown including routing and fallback text. Briefs are separate.
The evidence columns count minified JSON including applicable decisions,
which are mandatory constraints and never dropped. Even charging the full
evidence against the discretionary cap, every case fit.

| Task | Expanded | Calls | State B | Brief B | Current B | Compact B | Cold p95 ms | Warm p95 ms | Setup ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Migration | ABC | 4 | 1096 | 584 | 2412 | 2014 | 101.54 | 46.93 | 468 |
| Annotations | DEF | 4 | 1104 | 592 | 2442 | 2045 | 104.73 | 47.24 | 447 |
| Retry | GH | 3 | 549 | 0 | 1851 | 1580 | 94.11 | 37.90 | 432 |
| Resume | JK | 5 | 1383 | 1168 | 1950 | 1680 | 106.31 | 49.39 | 483 |
| Support | L | 3 | 549 | 0 | 1321 | 1190 | 100.82 | 40.42 | 403 |
| Pagination | PQR | 4 | 1189 | 677 | 3043 | 2637 | 106.24 | 50.85 | 461 |
| Thumbnail | ST | 3 | 549 | 0 | 1896 | 1633 | 97.33 | 44.05 | 457 |

All 280 lookups reconstructed the original structured search exactly.
For each hit, the compact representation omits title, family, kind and
recording time together only when identical in its expansion. Source times
are in titles because the fixture writes generate new recording times.
The synthetic reference maps to the exact runtime reference in the
[results](../scripts/retrieval_results.jsonl). Checkpoint show omits explicit
authority. We treat fixture handoffs as caller assertions using the input
contract and check the brief disclaimer. Standalone checkpoint expansion
does not establish authority.

## Correctness and limits

On the five approved development tasks, both representations returned all
eight required and both helpful records. The [proposed actions](../scripts/retrieval_actions.csv)
cite all eight required records. One misleading record returned (audio F)
was irrelevant to annotations and unused. The superseded retry instruction I
was absent. The latest bootstrap selected K in the observed export replay,
but search recovered J too. Their equal source times require clarification.
Online evidence L leaves offline support unknown. These are manually written
first steps shared by both outputs. Development labels were visible. No
agent executed the tasks, so time to correct action and completion, token
use, energy and cost savings are unknown.

### Reserved review after output lock

The private digest and both embedded snapshots matched after the outputs
were committed at 88c4dcdc. Both representations recovered and cited all
five required records across the two reserved tasks. Neither exposed a
prohibited record. The thumbnail plan matched the review on preservation
and test coverage. The pagination investigation started with the failing
test, consistent with the review. It also cited one record labeled misleading.
The proposed action treated cursor compatibility as a constraint on a
future fix. The evidence for investigating the page boundary came from
the failing test and the tied timestamps. The reviewer later expressed
uncertainty about this rating. Keep the original score for both outputs
and flag the citation as disputed. Excluding that single judgment leaves
zero other misleading citations and changes no required coverage. This
case cannot establish a ranking failure. Future reviews should distinguish
evidence for the first step from constraints on a later fix and allow an
unsure response. These judgments compare the locked actions with the
review's key points. They are not independent human adjudication.

Each case used 20 fresh MCP processes and 20 warm repeats in the last
process, with uncontrolled OS caches. P95 is observation 19 in sorted
order. Wall time includes both encodings and reconstruction, excludes
shutdown and validation. Setup includes Git, initialization and indexing
during writes. The entire seeded .llewm tree was 1,565,111 bytes per case.
Maximum Linux child RSS across seed and server processes was 38,372 KiB.
These are proxies for index build, storage and process memory. No separate
index was built. No external services or paid runs were used.

## Reproduce from components/continuity

    python3 -IB scripts/retrieval_snapshot_test.py
    python3 -IB scripts/retrieval_baseline_test.py
    python3 -IB scripts/retrieval_baseline.py
    python3 -IB scripts/retrieval_score.py

Keep the committed outputs intact. Results include hashes of the final
warm bootstrap, briefs and evidence for each representation in current,
compact order. Generated IDs, timestamps, byte counts and timings can vary.
The scorer checks the locked output files. On the reviewer's machine,
supply the original sealed file to verify SHA-256 and both embedded
snapshots before scoring. Compare the proposed first steps with the
private responses locally. Only report counts and judgments.

    python3 -IB scripts/retrieval_score.py ~/retrieval-v1-pagination.json
