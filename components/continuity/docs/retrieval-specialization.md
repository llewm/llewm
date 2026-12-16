# Should Llewm train a local reader?

**Defer training.** Validate language normalization on fresh tasks first. If unfamiliar
phrasing still drives expensive escalations, the candidate worth testing
is a reader that proposes a relation and a supporting row. Keep project
scope, replacements, direction, units and citation checks deterministic.
Copy the value from the verified row. Escalate on uncertain interpretation
or competing evidence.

## Where decisions get stuck

[Full-text Porter](retrieval-pretrained-results.md) supplied all required
references on 22/22 evidence-bearing requests. MiniLM matched that coverage.
With the same subject reader every search method got only 9/24 decisions
right. A new embedding has no missing citation to recover on this set.

In the [displacement replay](retrieval-displacement-results.md), local
recovery answered 10/18 supported requests. The remaining terms after rewriting the
eight misses come from comparing [requests](../scripts/pretrained/requests.txt)
with [notes](../scripts/pretrained/notes.csv). See the replay below.

| Requests | Possible cause | Cheapest comparison |
|---|---|---|
| 2, 3 | “lets”, clear/clearance and retries/retry | Test morphology separately from scoped aliases. Preserve outbound. |
| 6, 13, 21, 24 | “at” on both 6 and 13, “does” and “offer” on 21, “records” on 24 | Inspect unmatched terms and test limited question templates. Check for collisions before dropping a term. |
| 8 | “preview” points to a photo while “compact apple list” supports a thumbnail | Compare field-aware phrase matching with a reader scoring the whole request against each row. |
| 15 | “does” and “run” remain unmatched. “How often” implies an interval | Compare an interval template with learned relation selection on new wording. |

On these known examples, mapping retries → retry and clear → clearance
added only 3. Dropping at, does, offer and lets alone added 6, 13 and 21.
Together the changes also recovered 2, for **15/24 local answers** with
no wrong accepts. This leaves 8, 15 and 24. The words were chosen after
inspection. Even “at” can matter for a location or time. Keep these
changes out of production pending independent tests.

The [direction study](retrieval-roles-results.md) illustrates
the tradeoff. Role checks prevented two wrong answers. Phrase rules gained
ten decisions but missed variants including “inches across” and “daytime”.
Generalizing across wording is plausible. The studies reuse themes and
have different readers and scoring contracts, so their counts cannot be
pooled as independent evidence of demand.

On 5, 10, 14 and 22 a local reader could ask for the missing distinction
but would still need the user's choice. On 18 and 23 only stale or
out-of-scope rows directly answer the question. Require exhaustive eligible
evidence before claiming absence. Keep these six cases out of the estimate
for additional single answers. A confident guess would hide a failure.

## What would pay for training?

Compare with the best cheaper system at equal verified task success.
Over one year let F be incremental setup plus upkeep, N all requests,
p the fraction of all requests newly avoiding agent work after losses,
v the marginal cost avoided per such request and c the average extra
running cost across all requests, including retries and corrections.
Break-even requires `N × (p × v − c) ≥ F`. If the margin is zero or
negative, volume cannot repay setup.

For illustration only, allow $600 for labeling, training and evaluation
plus $50/month for maintenance and revalidation. With $0.04 avoided per
independent escalation and $0.002 extra per request, $1,200/year needs
35% incremental coverage at 100,000 requests or 8% at one million.
Even recovering all eight would add only 33.3 percentage points on this
mix before simpler fixes. After the five exploratory gains,
recovering all three remaining answers (3/24) would need 400,000
requests a year at these prices. Recovering only two needs 900,000. Neither scenario
estimates traffic or bills. With a shared batch the call count stayed
at one. If no marginal cost disappears, there is no payback.

## Conditions for a separate experiment

* Keep the exposed synthetic cases as regressions. Before collecting
  examples, record provenance, permitted training and redistribution
  uses, retention and deletion terms for inputs, labels and derived
  artifacts. Check base model and teacher terms separately. Exclude
  material with unclear rights. Local access confers no training grant.
  This assessment uses no private corpus, teacher calls or training.
* Freeze fresh project and phrase-family holdouts before tuning. Include
  reversed roles, changed values, conflicting fields, missing evidence
  and cross-project decoys. Compare direct discovery, improved rules,
  a frozen pretrained baseline and any separately approved candidate
  with identical budgets and completion checks.
* Report paired wins and losses with uncertainty by project, exact
  values and current citations, clarification and abstention errors,
  and final task success after real fallback. Reject unsafe answers,
  privacy failures or lost mandatory context. Measure cold and warm
  latency, memory, human review, actual marginal agent charges under
  caching and batching, and upkeep for rules as well as weights.
  Revisit training only if recurring residual demand can clear the
  threshold under conservative assumptions. Savings remain unresolved.

## Replay the exploratory comparison

Run from `components/continuity/scripts` with `python3 -B`. Only the
in-memory recovery rewrite changes. Ranking and verification stay fixed.

```python
import retrieval_displacement as d
from retrieval_displacement_score import decision

notes = d.history(data=d.DATA)
key = [decision(a, notes) for a in (d.DATA / "answers.txt").read_text().splitlines()]
original = d.rewrite
for drop in [set(), {"at", "does", "offer", "lets"}]:
    for aliases in [{}, {"retries": "retry", "clear": "clearance"}]:
        def rewrite(query):
            terms = d.words(original(query)) - drop
            return " ".join(aliases.get(w, w) for w in terms)

        d.rewrite = rewrite
        trials = d.run(True)[1]
        accepted = {i: a for i, (a, _, _) in enumerate(trials, 1) if a}
        print(sorted(accepted), [i for i, a in accepted.items() if a != key[i-1]])
```
