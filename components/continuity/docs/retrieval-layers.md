# How much is a local answer worth?

Use the [shadow design](retrieval-context.md) to measure several policies.
Keep its original strict arm as a reference. For optional, reversible
lookups also compare policies that tolerate some wrong singles. No rate
has been accepted for deployment. A wrong suggestion, a wrong answer
silently used, and a failed task are three different outcomes.

For a model-free control spanning handoffs, actions, work items, decisions
and claims, see the [mixed-family resume study](retrieval-resume.md).

## Can a CPU model help on only a few packets?

Post hoc replay of [saved CPU selections](retrieval-readers.md). Keep
literal single answers. On other packets try the cheap plural and
retrieval-order heuristic. In the checked variant ask the MS MARCO
cross-encoder to confirm only the new singles. In the last two variants
also try Qwen3 Reranker 0.6B only when the literal reader returned an
empty set and the packet contains rows. Defer every unresolved case.
Count packets sent to each reader, even when it declines to answer.

| MiniLM search, 20 requests | Correct singles | Wrong singles | Deferred | Cross / Qwen packets |
|---|---:|---:|---:|---:|
| Literal | 7 | 0 | 13 | 0 / 0 |
| Heuristic additions | 9 | 1 | 10 | 0 / 0 |
| Checked additions | 8 | 0 | 12 | 3 / 0 |
| Checked plus empty-set recovery | 11 | 0 | 9 | 3 / 7 |
| Heuristic plus empty-set recovery | 12 | 1 | 7 | 0 / 7 |

The check kept 9, rejected a correct 6 and caught the unsupported audio
upload answer on 17. The Qwen reranker recovered 3, 4 and 7 on MiniLM,
and none on FTS. Keeping it away from existing ties also avoided its
wrong single on 16. This routing was devised after inspecting results.
Both retrievers share the same questions. These are simulated proposals,
not measured task outcomes or timed cascades. MiniLM search itself costs
CPU on every request. Each model packet may involve several row scores.

On this sample the last policy trades two fewer referrals for one extra
wrong answer and one extra correct answer relative to the checked version.
Its observed error is 1/13 of accepted answers and 1/20 of requests.
Even 0/11 in the checked version gives little assurance about rare errors.
Do not pool these data with the separate 24-question GPU replay.

## Offline cascade replay

From `components/continuity/scripts` run the following with Python 3.10+
on Linux. Only the checked-in synthetic fixtures are needed.

```sh
python3 -IB retrieval_cascade.py
python3 -IB retrieval_cascade.py --trace --reader-ms 100
python3 -IB retrieval_cascade_test.py
```

Each JSON summary counts singles against the separate answer key.
`--trace` adds per-request packet references, stage selections, reasons
and copied proposals. These are optional suggestions only. Mandatory
discovery stays unchanged. A missing reader, invalid selection, stale or
out-of-scope row, or exceeded budget defers. `--calls` caps combined
cross and rank calls per request (0–2). `--reader-ms` rejects results
over a cumulative saved reader time. It simulates a deadline after the
fact and does not interrupt inference or cap search time.

On the 20 CPU requests, selective search tries FTS first and uses MiniLM
only when the literal set is empty. It preserves all checked proposals
with 7 dense searches instead of 20. The permissive policies still miss
on request 17 but choose **different** unsupported upload limits when
the packet order changes.

| Selective search variant | Correct | Wrong | Deferred |
|---|---:|---:|---:|
| Checked plus recovery | 11 | 0 | 9 |
| Drop order and its check (`recover`) | 10 | 0 | 10 |
| Drop cross check (`add+recover`) | 12 | 1 | 7 |
| Drop reranker (`check`) | 8 | 0 | 12 |
| Drop dense search (FTS checked plus recovery) | 8 | 0 | 12 |

The saved search, packet and literal CPU times sum to 25.8 ms for
selective search versus 72.4 ms for MiniLM throughout, excluding setup.
Reader time dominates. The checked selective route has 6.18 s replayed
reader p95 (nearest rank across all requests, zero for skipped readers,
full recorded times even for rejected outputs). Both 100 ms and 5 s
budgets reject all seven reranker outputs, leaving eight correct singles.
Try the cross check alone for a latency-sensitive comparison. These
sums omit startup, fallback and contention. They cannot establish live
latency, peak memory or cost per successful task.

On the separate [24 context questions](retrieval-context.md), recovery,
subject and context yield 10, 13 and 18 correct singles respectively.
The strict `guard` rejects every context addition with unmatched terms,
leaving 10. Ignoring “at” and “does” in `content` raises that to 12.
Both defer the extra virtual tour probe. These post hoc word checks
discard useful paraphrases. Neither can establish qualifier support.

## Isolate the operations

- **Search and scope.** Filter project, replacements and permissions in
  code. Keep competing results. Compare FTS with selective dense recovery.
- **Contextual ranking.** First try lexical context, then a small CPU
  cross-encoder on contested rows. Compare subject alone against subject
  plus rationale and evidence. Separately test this prompt on a small
  instruction model with the same packet and a constrained output.

  > Which rows address the requested property of the requested object?
  > Compare every row. Use the rationale to interpret paraphrases.
  > Keep all plausible alternatives when the request omits a distinction.
  > Exclude rows contradicting explicit qualifiers. Return only a JSON
  > array of row numbers in ascending order, or [] if none qualify.

- **Qualifier check.** In a separate pass give only the request and a
  proposed row. Ask which explicit requirements are unsupported, using
  positions in a fixed list of request phrases. Include unfamiliar variants
  like virtual tour capacity. Measure missed requirements as well as false
  vetoes. Keep unrecognized phrases visible even if ranking ignored them.
- **Resolution.** Validate positions and copy values in code. Preserve
  competing references for clarification. Time out to normal discovery.
  Never let a score confer authority or remove mandatory context.

Test each stage alone and remove it from the complete pipeline to measure
its marginal effect. Reuse frozen packets for prompt comparisons. Log
invocation frequency, cold starts, resident memory, CPU time, energy and
end-to-end p95 including fallback. In the earlier MiniLM run the cross-
encoder took 42 ms warm p95 and 110 MiB peak. Qwen reranking took 7.9 s
and 819 MiB. Start with the cross-encoder. The proposed prompt needs
separate measurements on a generative model.

## Compare policies at matched task quality

For an approved end-to-end experiment add a **no optional backing store**
arm with the same required guidance, current workspace and tools. Compare
it to frontier discovery with store access on every task and to each
local cascade with frontier fallback. Keep the same frontier model,
initial state, completion checks and retry allowance. Isolate runs to
avoid leaking discoveries. Count unsupported guesses in every arm.
Shadow outputs alone cannot establish what a different agent would do.

Before testing, classify impact and reversibility independently of scores.
Keep authority, privacy, mandatory evidence and consequential actions
outside the optional error budget. For low-impact suggestions plot coverage
against wrong singles per accepted answer at illustrative ceilings of
0%, 1%, 2% and 5%. Also report errors per request, downstream corrections,
verified task success, and worst affected project and task class. Choose
thresholds on development projects only. Freeze them before held-out use.
Show uncertainty by project and mark any ceiling without sufficient data
as unresolved. Do not treat a rank score as a probability.

For each arm divide all actual costs by verified successes, including
failed work and corrections as in the shadow protocol. Separately vary
the assumed loss per undetected mistake. For two policies on equal task
counts, divide net measured savings before that loss by extra undetected
mistakes to find the break-even loss per mistake when both differences
are positive. Avoid double counting observed repair costs. Report any
change in task success alongside cost. A cheaper policy may still be
unacceptable for a particular class. No private or paid runs are implied.

## Exploratory error ceilings

Restrict this calculation to optional, reversible suggestions. Freeze
the selective literal, checked, checked plus recovery and unchecked plus
recovery variants above as development comparisons. On the separate
context suite use recovery and lexical context. Keep the virtual tour
failure as a separate stress test. Consequential actions and mandatory
discovery remain outside this experiment.

| Suite | Variant | Coverage | Wrong / accepted | Wrong / requests |
|---|---|---:|---:|---:|
| 20 | Selective literal | 35% | 0/7 | 0/20 |
| 20 | Checked | 40% | 0/8 | 0/20 |
| 20 | Checked plus recovery | 55% | 0/11 | 0/20 |
| 20 | Unchecked plus recovery | 65% | 1/13 | 1/20 |
| 24 | Recovery | 42% | 0/10 | 0/24 |
| 24 | Lexical context | 75% | 0/18 | 0/24 |

At each illustrative ceiling (0%, 1%, 2%, 5%) the highest observed
coverage within these variants is 55% and 75% respectively. The 65%
variant fails even the 5% ceiling because its conditional error is 7.7%.
**All four ceilings remain unresolved.** Even with independent trials
and a fixed policy, zero errors in n accepted answers would give a
one-sided 95% binomial upper bound of `1 - 0.05^(1/n)`, or 23.8% at 11
and 15.3% at 18. With zero errors, reaching bounds of 1%, 2% and 5%
would take at least 299, 149 and 59 independent accepted answers
respectively. No finite sample establishes zero risk. These are planning
examples only. The exposed questions informed the policies, share
settings and cannot estimate variation across projects.

## Focused prompts on one CPU thread

Use the [reader environment and pinned gen.gguf](retrieval-readers.md).
The [runner](../scripts/retrieval_focus.py) uses only the generator,
NumPy and llama-cpp-python with its dependencies. Each arm starts a
fresh process. To reproduce from the scripts directory, set MODEL_DIR
to the directory containing gen.gguf and run the following.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for arm in original subject rank ambiguity check; do
    python3 -IB retrieval_focus.py "$MODEL_DIR" "$arm" || exit 1
done > replay.jsonl
python3 -IB retrieval_focus_score.py replay.jsonl
python3 -IB retrieval_focus_test.py
```

The [scorer](../scripts/retrieval_focus_score.py) checks the prompt
and ordered packet digest against the [saved run](../scripts/pretrained/focus.jsonl).
The first four arms see identical full-text search candidates. Original
uses the earlier joint selection instruction. Rank uses the focused
prompt above without the sentence about omitted distinctions. Ambiguity
adds that sentence. Subject uses the ambiguity prompt with only subjects
and values. All use a prefilled opening bracket and constrained position
lists. Exact requires the whole reference set, including both alternatives
on four questions and no selection on two. Added singles count only the
14 requests left unresolved by deterministic recovery.

| Prompt | Exact /24 | Exact alternatives /4 | Correct singles | Wrong singles | Added correct / wrong |
|---|---:|---:|---:|---:|---:|
| Original | 10 | 2 | 8 | 0 | 4 / 0 |
| Subject | 16 | 1 | 15 | 4 | 6 / 4 |
| Rank | 17 | 0 | 17 | 7 | 7 / 7 |
| Ambiguity | 18 | 1 | 17 | 5 | 7 / 5 |

Adding the ambiguity sentence fixed the dimensions pair on 10. On 14
it included both shuttles but also the express train. Adding context
to Subject recovered 16 and 24 but introduced a wrong day train answer
on 18. Every correct addition was already covered by lexical context,
which also resolved the commuter interval on 15. Keep the model-free
comparison. The ambiguity arm's 18 exact sets include a pair, whereas
the lexical result counts 18 correct singles.

The separate check presents ten hand-built requests with one proposed
row and four numbered requirements each. Overnight counts as night.
Shuttle seats cannot establish train seats even when the rationale
mentions trains. Only one list was exactly right. The model missed
4 of 7 unsupported requirements and flagged 19 of 33 supported ones.
It flagged capacity instead of virtual on the virtual tour probe.
Any flag would reject every proposal, including all four fully supported
controls. Do not use this prompt as a veto.

| Prompt | Setup + first (s) | Warm p95 (s) | Total CPU (s) | Peak RSS (MiB) |
|---|---:|---:|---:|---:|
| Original | 3.07 | 1.88 | 40.45 | 780 |
| Subject | 2.93 | 1.38 | 28.51 | 789 |
| Rank | 3.14 | 1.61 | 35.83 | 783 |
| Ambiguity | 3.13 | 1.54 | 34.97 | 808 |
| Check | 2.33 | 1.48 | 12.76 | 780 |

One pass on an i5-1240P with concurrent Go tests. Setup starts at
reader initialization after packet construction and file verification,
so file pages can already be cached. Warm p95 uses nearest rank on
the remaining 23 or 9 calls. CPU includes setup. Memory is the process
high-water mark. Search, fallback, energy and agent costs were unmeasured.

## Held-out shadow scoring v1

Run `python3 -IB scripts/retrieval_heldout.py` from the component for a
synthetic example. Run [the tests](../scripts/retrieval_heldout_test.py)
the same way. This freezes the [scoring function](../scripts/retrieval_heldout.py)
before collection. It does not select a CPU model or authorize a trial.

Use the [shadow protocol](retrieval-context.md) for sampling and blinded
review. Before seeing predictions, lock the development project exclusions,
one opaque ID per distinct task family, project, task class, pilot or stress
membership and these independent labels.

- Low impact means a bad suggestion costs at most another lookup. Mark
  changes to persistent state, permissions or external commitments
  consequential. Mark a suggestion reversible only if it can be discarded
  without repair. Treat uncertain consequences as consequential.
- Protect mandatory evidence, authority, privacy and uncertain boundaries.
  Only low-impact, reversible, unprotected requests enter optional metrics.
  Every single outside that budget is a protocol violation even if correct.
- List the references that each independently suffice. Require escalation
  for absence, ambiguity or a necessary combination of sources by giving
  an empty tuple. Hold unresolved reviews out and log them separately.

Freeze one development-selected policy per arm before collection. Compare
deterministic recovery, recovery with lexical context, and the CPU candidate
on the same cases. Supply a validated single reference or `None` for
deferral per arm, including timeouts and invalid generations as deferrals.
Missing runs invalidate the comparison. Audit packet membership, mandatory
context and privacy separately. Keep frontier discovery unchanged.

Report pilot counts by project and class, highlighting the largest observed
conditional errors with their denominators. Compare CPU gains, losses and
new errors against lexical on paired requests. Keep stress results separate.
The fixture deliberately gives CPU one gain, one loss, one missed escalation
and one protected single. It measures no task outcomes.

### Interpreting project uncertainty

Report both pooled wrong singles per accepted single and the equal-weight
mean of that fraction across projects with at least one acceptance. Never
assign zero error to an arm with no acceptances. For a fixed policy and
independently sampled, exchangeable accepting projects, the probability
of any error in a project bounds the mean project fraction from above.
With zero errors in P accepting projects, report the one-sided 95% upper
bound `1 - 0.05^(1/P)` for that probability. A hundred accepted answers
in one project still give 95%. Even a hundred independent error-free
projects give about 2.95%, leaving the 1% and 2% ceilings unresolved.

`observed_above` flags a pooled rate above the illustrative ceiling.
`within_project_bound` applies only to the error-free project calculation.
Other cases stay unresolved. The bound cannot certify pooled request risk,
multiple policy comparisons, dependent projects or deployment safety.
Only set `independent_projects=True` with a justified sampling design.
Otherwise omit the bound, retain descriptive flags and leave all
ceilings unresolved. Any silent error or safety violation still blocks
automatic use. No shadow score establishes savings or verified success.
