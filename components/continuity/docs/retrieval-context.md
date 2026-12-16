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
Divide total actual spend including failed work by verified successes.
Separate uncached input, cached input and output charges, local energy,
indexing, inference, maintenance and any training amortized over stated
volumes. Report human time, device limits and break-even sensitivity
separately. Keep estimates separate from receipts. Without actual costs
and independent task outcomes, savings remain unresolved.

The [CPU layer replay](retrieval-layers.md) adds a no-store comparison
and explores nonzero error budgets for optional lookups.
