# How much is a local answer worth?

Use the [shadow design](retrieval-context.md) to measure several policies.
Keep its original strict arm as a reference. For optional, reversible
lookups also compare policies that tolerate some wrong singles. No rate
has been accepted for deployment. A wrong suggestion, a wrong answer
silently used, and a failed task are three different outcomes.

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

Reproduce from `components/continuity/scripts` with Python.

```python
from retrieval_readers_score import DATA, RESULTS, inputs, observations, resolve
import json

labels = (DATA / "answers.txt").read_text().splitlines()
for source in map(json.loads, (DATA / "results.jsonl").read_text().splitlines()):
    runs = {r["reader"]: r["trials"] for r in observations(RESULTS)
            if r["source"] == source["arm"]}
    for policy in ("literal", "add", "check", "check+recover", "add+recover"):
        correct = wrong = cross = rank = 0
        for i, ((_, rows), label) in enumerate(zip(inputs(source), labels, strict=True)):
            literal, order, check, recover = [runs[k][i]["ids"]
                                             for k in ("literal", "order", "cross", "rank")]
            ids = literal
            if len(literal) != 1 and policy != "literal" and len(order) == 1:
                verify = policy.startswith("check")
                cross += verify
                ids = order if not verify or check == order else []
            if not literal and rows and policy.endswith("+recover") and not ids:
                rank += 1
                ids = recover
            answer = resolve(ids, rows)
            if answer and len(answer[0]) == 1:
                correct += answer[0] == [label]
                wrong += answer[0] != [label]
        print(source["arm"], policy, correct, wrong, len(labels)-correct-wrong, cross, rank)
```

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
