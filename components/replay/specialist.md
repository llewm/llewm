# Entry criteria for a specialist replay arm

Prepare eligible cases for the [four-arm replay](prospective.md)
independently. A specialist is a possible fifth arm. The capture tool
currently supports four. Do not repurpose an existing arm, change a case
after its freeze or use evaluation examples to fit a candidate.

## Why a perfect development score would be insufficient

On the exposed [direction diagnostic](../continuity/docs/retrieval-roles-results.md),
four additional query rewrites took the phrase reader from 27/32 to 32/32.
Both variants scored 32/32 on the earlier sufficiency packets. These are
post-hoc regressions. Two deliberately constructed counterexamples show
what the aggregate misses.

| Requested route | Only available evidence | Expected | Phrase reader | Extra rewrites |
|---|---|---|---|---|
| Freight between Ridge and Bay | Ridge to Sea via Bay | Defer | Deferred | Wrong answer |
| Ferry from Lake West to Lake East | Lake East to Lake West | Defer | Wrong answer | Wrong answer |

The new between rule discards the relationship and leaves two names.
The existing endpoint parser checks just the first word of each place.
A narrow language model could also learn these shortcuts. Require exact
source and destination spans and a check that distinguishes stops from
endpoints. Keep these examples in development.

Reproduce from the Git root with synthetic files only.

```sh
cd components/continuity
python3 -IB - <<'PY'
import re
import sys
sys.path.insert(0, "scripts")
from retrieval_roles import DATA, select
from retrieval_sufficiency import inputs, DATA as OLD
from retrieval_sufficiency_score import resolve, label


def phrases(question, rows):
    return select("phrases", question, rows)


def specialist(question, rows):
    q = re.sub(r"\bbetween (\w+) and (\w+)\b", r"\1 \2", question.lower())
    q = re.sub(r"\b(pixels|inches) (across|wide)\b", r"\1 width", q)
    q = re.sub(r"\bovernight\b", "night", q)
    q = re.sub(r"\bdaytime\b", "day", q)
    return phrases(q, rows)


for reader in (phrases, specialist):
    for folder in (DATA, OLD):
        keys = (folder/"key.txt").read_text().splitlines()
        hits = sum(resolve(reader(q, rows), rows) == label(key, rows)
                   for (q, rows), key in zip(inputs(folder), keys, strict=True))
        print(reader.__name__, folder.name, hits, len(keys))
    for q, subject in (
        ("How many hours for freight between ridge and bay?",
         "freight from ridge to sea via bay hours"),
        ("How many minutes for the ferry from lake west to lake east?",
         "ferry from lake east to lake west minutes"),
    ):
        rows = [dict(subject=subject, project="A", status="current", value=1, ref="r")]
        print(reader.__name__, "wrong" if reader(q, rows) else "deferred")
PY
```

## Proposed comparison before paid replay

Start with fresh invented work histories and isolate phrase families,
project names and task templates across development and evaluation.
Pair each supported request with one minimal change that should change
the answer, force a clarification or make the evidence insufficient.
An independent reviewer should lock the expected action, acceptable
source sets and disallowed sources before predictions. Keep private
prospective cases entirely outside model development.

| Capability | Controlled comparison | Failure to count |
|---|---|---|
| Intent | Given identical wording, classify resume, historical lookup, change, constraint or ambiguity | Resolving an explicit old reference to the latest head |
| Ranking | Give each ranker the same eligible pool and budget | Missing a required source or promoting an unrelated task |
| Interpretation | Supply the same packet including the correct evidence | Incorrect relation, unit, scope, direction, value or citation |
| Abstention | Remove a required source or add an equally authoritative conflict | Giving an unsupported answer or hiding the conflict |

Use linked Porter, frozen MiniLM and the strongest deterministic reader
as controls. Test one substitution at a time, then the combined system.
With separate approval, compare a small intent classifier, a pairwise
relevance ranker and a constrained reader trained to return source spans.
Keep facts in the store. Swap values and reverse replacements at evaluation
time without retraining. Verify authority, currentness and exact citations
outside the model. Record the training source rights, split hashes, model
revision, seeds, cost and disposal plan before fitting anything.

Report paired gains and losses by project and failure type. Include wrong
answers, missed clarifications, unnecessary deferrals, latency, memory and
maintenance. Reject automatic use on any unsupported answer, privacy or
mandatory-context failure. Only propose a fifth arm if it recovers additional
verified successes or avoids fallback at preserved success on fresh cases.
Measure actual frontier tokens per verified success in matched replay.
A development score cannot establish those savings.
