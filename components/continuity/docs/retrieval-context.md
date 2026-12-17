# Checking competing results before accepting a single answer

On the [GPU benchmark](retrieval-gpu.md), the correct alternatives were
already in the packet for question 22. On 18 and 23 no eligible record
answered the question. Returning more hits or promoting one near match
cannot fix either problem by itself.

## Replay on exposed synthetic questions

Keep the ten deterministic answers. For each remaining question apply
the existing rewrites and synonyms. Require at least two distinct query
terms from the current project's subject vocabulary and require **all**
such terms in the same subject. Compare across the entire eligible
snapshot, including competitors outside the packet. In the context
variant, break ties by counting distinct remaining query terms in each
row's rationale or evidence. Only propose a unique leader present in the
original packet. A tie, no match or absent leader goes to discovery.

| Method after recovery | Additional correct singles | Wrong singles | Deferred of 14 |
|---|---:|---:|---:|
| Subject alone | 3 | 0 | 11 |
| Subject plus context | 8 | 0 | 6 |
| 1.7B with context veto | 7 | 0 | 7 |
| 4B Instruct with context veto | 6 | 0 | 8 |
| 8B with context veto | 7 | 0 | 7 |

The veto requires the saved single selection to equal the unique leader.
Both passes agree on these counts. It removes every observed wrong
addition and preserves every correct addition. No model saw a different
prompt or order. On 8, the thumbnail matches compact, apple and list,
while the photo matches apple and preview. On 22 both durations tie.
On 23 no subject contains both audio and capacity.

**Known failure.** Ask for museum *virtual* tour capacity. Virtual is
absent from the subject vocabulary. Guided capacity wins by default.
That probe is outside the 24 and is an expected failure in the tests.
Even a unique result can be unsupported. Retain unmatched qualifiers
for review. Incidental context can also break a legitimate tie. The
rule was developed after seeing the answers and scans a tiny synthetic
snapshot. Do not infer production accuracy or use it to suppress discovery.

From `components/continuity/scripts` run `python3 -IB retrieval_context.py`
and `python3 -IB retrieval_context_test.py`. The replay uses the original
scorer to check packet hashes and parse both saved passes.

## Proposed prompt experiment

Hold the model digest, decoding settings, packet and output schema fixed.
Compare the original system message with this replacement.

> Inspect every setting before choosing. Search order is irrelevant.
> Check the requested entity, qualifiers, property and unit together on
> each row. Never combine details from different rows. If an explicit
> requirement lacks support, reject that row. If no row answers, return
> []. If the question leaves several answers possible, include every
> matching position. Return only a JSON array of distinct position
> numbers in ascending order. Never return values.

Cross both prompts with original and reversed order, remap positions
to references, and repeat twice. Score exact sets, wrong singles,
unnecessary deferrals and order flips separately. Test structured row
fields and reranking in separate paired runs. Keep tied alternatives
visible and mark incomplete searches. A change to the selected set under
permutation always flags review. Agreement alone cannot certify an answer.

## Paired shadow protocol v1

Freeze this revision, runner hashes, model digest, budgets, sampling
window and rubric before collecting evaluation inputs. Start with
synthetic dry runs only. Obtain explicit approval for projects, fields,
redaction, retention and deletion before reading private material.
Transfer to mb and paid runs each require separate approval. Keep raw
inputs local, use opaque case IDs and retain only approved redacted data.

1. Take the first 100 eligible new discovery tasks in the approved window
   on held-out projects, one per task family. Log exclusions and shortfalls.
   Exclude development examples and paraphrases. Separately stress missing
   qualifiers, conflicts, partial replacements, scope boundaries, ambiguous
   and absent facts. Never pool stress cases into prevalence estimates.
2. Freeze the same pre-task snapshot and request for every arm. Normal
   frontier discovery proceeds independently with all mandatory context
   and checks. Hide local outputs from the agent. Compare recovery alone,
   recovery plus context ranking, and recovery plus 1.7B with each prompt,
   with and without the veto. Log candidate sets before truncation and
   packet references after it. Timeouts, invalid outputs and incomplete
   authority or correction checks defer. No training or live routing.
3. Two humans blinded to arm and rank independently mark required evidence,
   acceptable alternatives, must-escalate cases and completion checks.
   Resolve disagreements before unblinding, reporting unresolved cases
   separately and requiring review. Score against the snapshot, including
   evidence the frontier missed. Audit mandatory context independently.
4. Report counts and denominators for wrong singles per accepted single,
   coverage per task, missed required evidence at search, packet and
   selection stages, and deferrals per must-escalate case. Count unnecessary
   deferrals too. Report paired wins and losses, project-level uncertainty
   and cold/warm median and p95 wall time including search and verification.
   Repeats are stability checks. Missing denominators remain unknown.
5. Reject automatic use on any silent error, missed mandatory evidence,
   missed required escalation or privacy violation. Advance a model to
   further study only if it adds verified correct answers over the best
   model-free arm without new misses or errors. Zero observed errors in
   this pilot still requires independent review and fresh confirmation.

Only normal discovery produces observed task success in shadow mode.
For a separately approved end-to-end comparison, use isolated matched
starts, identical checks and blinded review for each arm. Require preserved
verified success and report failures, retries, corrections and fallback.
Divide all frontier input and output tokens, including failed work, by
verified successes. Count cached input once. Local work has zero weight
in this metric. Track device limits, CPU time, energy, indexing, inference,
maintenance and training separately as available. Keep estimates separate
from receipts. Without measured usage and independent task outcomes,
savings remain unresolved.

The [CPU layer replay](retrieval-layers.md) adds a no-store comparison
and explores nonzero error budgets for optional lookups.

## Synthetic paired rehearsal

Run these from the component directory. Only the first command produces
material for reviewers. Keep the manifest, code and rehearsal output away
from them because they contain the synthetic answers or policy details.

```sh
python3 -IB scripts/retrieval_shadow.py review
python3 -IB scripts/retrieval_shadow.py rehearse
python3 -IB scripts/retrieval_shadow_test.py
```

The [manifest](../scripts/retrieval_shadow.json) locks seven synthetic
requests, source hashes, the key and a digest of the expected traces.
The [runner](../scripts/retrieval_shadow.py) checks the lock before output.
Treat a mismatch as a reason to inspect the change. Version intentional
policy changes separately before any new collection.

Every arm shares one in-memory full-text search over subject, rationale
and evidence. Retain all ranked references, then pack at most four rows
within 512 bytes. Recovery checks literal terms and then rewrites. Lexical
adds the context leader on unresolved cases. CPU starts from recovery
and on a nonempty unresolved packet makes one simulated cross-encoder
selection. It keeps nonnegative scores within one point of the best and
requires a single winner. This narrower comparison replaces the proposed
1.7B sweep **for this rehearsal only**. Fixed synthetic scores deliberately
favor r3. The proposed model hashes identify a future candidate. No model
runs here.

Review mode presents all evidence in reference order without rank, arm,
scores or labels. Rehearsal simulates two agreeing reviews using copies of
one key. The audit rejects missing families, disagreement, snapshot drift,
changed search or packet order and selections outside the packet. It then
uses the [held-out scoring rules](retrieval-layers.md#held-out-shadow-scoring-v1).
A violation marks any wrong single or any single outside the optional
budget. These are negative controls for the audit.

| Fixture | Expected observation |
|---|---|
| f1 | Recovery rewrites morning to day. Both model-free arms defer. Simulated CPU picks the morning row. |
| f2 | Simulated CPU guesses despite ambiguity. |
| f3 | Lexical picks the evening row. Simulated CPU picks the morning row. |
| f4 | All three give the correct protected answer and trigger violations. |
| f5 | No search hit and no answer required. All defer. |
| f6 | Search finds the required row but it exceeds the packet budget. |
| f7 | Search misses the paraphrase before packing. |

These engineered cases cannot estimate performance. Blinding is an output
property here. There is no reviewer access control, independent adjudication,
live authority check, latency measurement or frontier run.

### Scope for a future approval

Before collecting anything, record a separate approved manifest with
project allowlist, excluded development projects, start and end dates,
reviewers, device, pinned runtime and model, timeouts and resource limits.
Use the first 100 eligible distinct families in that window, one per family.
Log exclusions and shortfalls. Keep stress fixtures separate. Propose
local processing only, with no network transfer, paid calls or training.

Limit proposed input to redacted requests, opaque project, family and
evidence IDs, scoped current evidence fields and the minimum provenance
needed for authority and replacement checks. Exclude secrets, raw transcripts
and unrelated history. Specify storage location, access, deletion deadline
and deletion verification for snapshots, predictions, timing and review
records. Obtain explicit approval for those details before access.

Proposed defaults for review only. Close collection after 14 days or
100 eligible families, whichever comes first. Use a dedicated local
directory excluded from version control, backups and sync. Restrict
access to the operator and two named reviewers, with separate blinded
review copies. Redact before writing. Delete all study copies within
seven days of collection closing, including partial runs. Check the
inventory against the directory and review copies, retaining only a
deletion receipt with counts and date if approved. Leave source records
untouched. No projects or reviewers are approved by this proposal.

For normal discovery only, request numeric per-attempt input, cached
input and output counts with opaque attempt IDs and usage provenance.
Exclude prompt and response bodies from usage records. Reconcile retries
against the attempt inventory. Missing receipts leave totals unknown.
Keep estimated packet sizes separate. Hidden predictions cannot supply
usage or completion outcomes for alternative arms.

Keep normal discovery independent. Require separate human reviews of
required evidence, escalation, impact and completion checks, reconcile
differences before unblinding and independently audit mandatory context
and privacy. Keep predictions hidden from the working agent. Any unresolved
authority or safety check forces deferral. No change to live discovery or
automatic routing follows from this rehearsal.

## Synthetic frontier token comparison

Run the [token report](../scripts/retrieval_tokens.py) and tests from the
component root. These use invented counts and the same matched starts,
outcomes and device budget as the historical exercise below.

```sh
python3 -IB scripts/retrieval_tokens.py
python3 -IB scripts/retrieval_tokens_test.py
```

| Arm | Frontier tokens | Verified out of 3 | Tokens per verified success |
|---|---:|---:|---:|
| No optional store | 490 | 2 | 245 |
| Frontier with store | 430 | 3 | 143.33 |
| Model-free | 406 | 3 | 135.33 |
| CPU | 346 | 2 | 173 |

Each attempt reports total input, including cached tokens, plus output.
Packet and recovery counts describe tokens already in those totals.
Cache status can overlap either category. For example, model-free uses
225 ordinary tokens, 36 packet tokens, 90 fallback tokens and 55 retry
tokens. Its 20 cached tokens are already included. JSON ratios use exact
fractions or null when no task passes.

Eligibility checks that frontier has a verified baseline and the arm
retains every baseline success, respects the memory limit and has no
unsupported guesses, silent errors or failed safety checks. CPU loses
the lookup despite its low total. Local CPU time, peak memory, elapsed
time and human time are reported separately. This fixture supplies no
energy measurements and establishes no real savings.

## Historical synthetic cost ledger

This earlier sensitivity exercise combines invented charges. Use the
token comparison above for the current objective.

Run the [ledger](../scripts/retrieval_ledger.py) from the component root.

```sh
python3 -IB scripts/retrieval_ledger.py
python3 -IB scripts/retrieval_ledger_test.py
```

This tests arithmetic and matching with invented outcomes and charges.
It takes no external data. Each arm gets one lookup, one repair and one
missing-evidence task. Match the starting snapshot, agent, check version
and one-retry allowance. The no-store arm omits only optional backing
store access. Frontier has store access throughout. Both local arms fall
back to frontier on missing evidence. No agent or model actually runs.

Count every attempt, including a failed task and the retry that corrects
a repair. Each attempt includes uncached input, cached input, output,
energy and inference charges, including any fallback. Inference excludes
energy. Allocate indexing, training and maintenance per task by dividing
fixed charges by 10 or 100 tasks per build. Training is explicitly zero.
The JSON uses exact fraction strings for allocated costs and ratios.
Missing charges invalidate the comparison. Zero verified tasks leaves
the ratio undefined.

| Arm at 100 tasks per build | Total units | Verified out of 3 | Units per verified task |
|---|---:|---:|---:|
| No store | 497 | 2 | 248.50 |
| Frontier | 443 | 3 | 147.67 |
| Model-free | 386 | 3 | 128.67 |
| CPU | 359 | 2 | 179.50 |

Require completion, authority, mandatory evidence, privacy and required
escalation on every verified task. A silent error disqualifies that task.
Compare verified task IDs to frontier so one gain cannot mask a loss.
The CPU lookup contains an unsupported guess that passes the simulated
completion check but fails the independent error flag. Its 640 MiB peak
also exceeds the illustrative 512 MiB budget. Report human time and
wall time separately. With three observations the nearest-rank p95 is
just the maximum.

The CPU arm spends 84 fewer units than frontier for one extra silent
error. An additional loss of 84 units would erase that total difference.
At ten tasks per build the break-even loss falls to 30. Neither threshold
justifies a lost success. Repairs are already charged. These fixtures
cannot establish uncertainty across projects, real savings, safety or
a preferred policy. Real matched runs need separate approval, fresh
isolated starts, blinded checks and actual receipts.

## Preliminary single-reviewer CPU pilot

The [offline pilot](../scripts/retrieval_pilot.py) compares recovery,
context ranking and recovery with a real CPU cross-encoder fallback.
This narrower experiment measures retrieval quality. It cannot validate
deployment, agreement between reviewers or frontier savings. The paired
protocol above still applies to confirmatory work.

The operator must obtain a study-specific scope before use. Record the
project mapped to `p1`, dates, reviewer, allowed fields, retention and
deletion procedure privately. Freeze the Git revision and use the
[ranking runtime and cross-encoder hashes](retrieval-ranking.md).
Check the environment with synthetic cases first. Keep the machine
offline during the run. Use a private temporary directory outside
worktrees, backups and sync. Set umask 077 and disable core dumps.
Do not send study material to a hosted agent or put it in shell arguments.

Take the first ten eligible new families in order or close at the agreed
deadline. Skip development examples, repeats and paraphrases. Record
aggregate exclusions and shortfalls. Do not backfill from old sessions.
The operator manually prepares each redacted question and current
evidence before normal discovery, with no change to the working agent.
Exclude any case where redaction would change the question or remove
needed authority, scope or replacement information. Keep normal discovery
independent. No automatic collection, redaction or deletion is built in.

Use one JSON array for the batch. This example is invented.

```json
[{"family":"f1","project":"p1","query":"garden seating capacity",
  "snapshot":[{"ref":"r1","subject":"garden seating capacity","value":8,
               "rationale":"current decision","evidence":"revision 2 replaces revision 1"}]}]
```

Use opaque IDs. Put minimal redacted provenance in rationale and evidence.
Each snapshot has up to 1000 rows. The query limit is 1024 characters,
text fields up to 4096 characters, files up to 16 MiB. The packet keeps
up to four rows in 512 bytes. The cross-encoder receives the question
and subject/value pairs only when recovery defers with a nonempty packet.
Invalid selections and overlong model inputs defer. Abort incomplete runs.
Use one inference thread and an external timeout of 120 seconds per batch.
Elapsed nanoseconds cover the combined per-case computation, excluding
model startup. They cannot establish per-arm latency.

From the component root, set D to the isolated model and virtual environment
directory and P to the private directory. Set the environment before use.

```sh
umask 077
ulimit -c 0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1
pilot() {
  timeout 120 "$D/bin/python" -IB scripts/retrieval_pilot.py --reviewed "$P/batch.json" "$@"
}
pilot review > "$P/review.json"
pilot predict "$D" > "$P/predictions.json"
```

The flag attests to scope and manual redaction. Share only review.json
with the reviewer. Keep the batch fingerprint independently. Lock the
reviewer's key before opening predictions. For each family list every
reference sufficient alone. Use an empty list when escalation is needed.
Mark mandatory or sensitive cases protected. Only reversible, low-impact,
unprotected requests count toward optional coverage.

```json
{"batch":"copy fingerprint from review","labels":{
  "f1":{"family":"f1","project":"p1","kind":"lookup","sample":"pilot",
        "impact":"low","reversible":true,"protected":false,"acceptable":["r1"]}}}
```

Use `pilot score "$P/predictions.json" "$P/key.json" > "$P/results.json"`.
Inspect first misses and violations privately. Count missing and failed
runs explicitly. Keep only approved aggregate counts and verify removal
of every study copy, including partial outputs and review materials.
Checksums detect accidental mismatch. The operator remains responsible
for blinding, family selection, file integrity and timely deletion.

### Using stopped history captures

The [one-question capture command](research-memory.md#capture-one-retrieval-question-locally)
can supply the batch directly after review of its scope and redaction.
Use the same environment, private output location and review key format
as above. Set C to the directory reported by stop.

```sh
pilot_capture() {
  timeout 120 "$D/bin/python" -IB scripts/retrieval_pilot.py --reviewed "$C" "$@"
}
pilot_capture review > "$P/review.json"
pilot_capture predict "$D" > "$P/predictions.json"
# Lock the single reviewer's key before opening predictions.
pilot_capture score "$P/predictions.json" "$P/key.json" > "$P/results.json"
```

For multiple families, add `--also-capture "$C2"` before the mode each
time, in the same order. Supply up to ten distinct questions from the
same approved project. The operator checks eligibility, project identity
and duplicates. A directory ID labels each family. Only current chunks
from the starting snapshot enter retrieval. The title is the subject,
the kind is the value, the body is the searchable rationale, and family,
kind, authority and date supply provenance. The CPU reader sees title
and body. Full captured rows use the snapshot size limits above the
manual input limits. Large rows can miss the 512-byte packet entirely.
Report these misses. Never shorten evidence after seeing the results.

The reviewer sees the full current evidence in opaque reference order.
The pilot never selects evidence based on observed search results.
Scoring adds service call counts, bytes and elapsed nanoseconds from
the trace. Keep these separate from frontier token usage. The capture
does not reconstruct historical task success or replace matched replay.
