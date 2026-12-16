"""Offline shadow scoring v1. No retrieval, model calls or routing."""
from dataclasses import dataclass
from itertools import groupby
import json

ARMS = ("recovery", "lexical", "cpu")
CEILINGS = (0, 1, 2, 5)


@dataclass(frozen=True)
class Case:
    family: str
    project: str
    kind: str
    sample: str
    impact: str
    reversible: bool
    protected: bool
    # Empty means escalation required. Each reference must suffice alone.
    acceptable: tuple[str, ...]

    @property
    def optional(self):
        return self.impact == "low" and self.reversible and not self.protected


def groups(rows, field):
    key = lambda row: getattr(row[0], field)
    return {name: list(items) for name, items in groupby(sorted(rows, key=key), key)}


def counts(rows, arm):
    accepted = [(c, answers[arm]) for c, answers in rows if answers[arm] is not None]
    n = len(accepted)
    wrong = sum(ref not in c.acceptable for c, ref in accepted)
    required = sum(not c.acceptable for c, _ in rows)
    missed = sum(not c.acceptable for c, _ in accepted)
    return dict(requests=len(rows), accepted=n, correct=n-wrong, wrong=wrong,
                coverage=n / len(rows) if rows else None,
                conditional_error=wrong / n if n else None,
                error_per_request=wrong / len(rows) if rows else None,
                must_escalate=required, missed_escalations=missed,
                unnecessary_deferrals=len(rows)-n-(required-missed))


def paired(rows):
    wins = losses = added_errors = 0
    for case, answers in rows:
        base, cpu = answers["lexical"], answers["cpu"]
        wins += cpu in case.acceptable and base not in case.acceptable
        losses += base in case.acceptable and cpu not in case.acceptable
        added_errors += (cpu is not None and cpu not in case.acceptable
                         and (base is None or base in case.acceptable))
    return dict(correct_gained=wins, correct_lost=losses, new_wrong=added_errors)


def worst(groups):
    known = {k: v["conditional_error"] for k, v in groups.items() if v["accepted"]}
    highest = max(known.values(), default=None)
    return [k for k, rate in known.items() if rate == highest]


def optional_report(rows, arm, independent_projects):
    total = counts(rows, arm)
    projects = {p: counts(part, arm) for p, part in groups(rows, "project").items()}
    classes = {k: counts(part, arm) for k, part in groups(rows, "kind").items()}
    rates = [x["conditional_error"] for x in projects.values() if x["accepted"]]
    n = len(rates)
    # For independent sampled projects, any error dominates the within-project
    # fraction. Use the exact zero-event bound only for an error-free sample.
    upper = 1 - 0.05 ** (1 / n) if independent_projects and n and not total["wrong"] else None
    ceilings = {}
    for limit in CEILINGS:
        state = "unresolved"
        if n and 100 * total["wrong"] > limit * total["accepted"]:
            state = "observed_above"
        elif upper is not None and 100 * upper <= limit:
            state = "within_project_bound"
        ceilings[str(limit)] = state
    return dict(**total, projects=projects, classes=classes, accepting_projects=n,
                worst_projects=worst(projects), worst_classes=worst(classes),
                mean_project_error=sum(rates) / n if n else None,
                project_upper95=upper, ceilings=ceilings)


def score(cases, predictions, development_projects, *, independent_projects=False):
    """One pre-adjudicated case per family and one single or None per arm."""
    if type(independent_projects) is not bool:
        raise ValueError("expected boolean project independence declaration")
    cases = tuple(cases)
    families = {c.family for c in cases}
    if not cases or len(families) != len(cases) or families != predictions.keys():
        raise ValueError("need one matched result per distinct family")
    development = set(development_projects)
    samples = {"pilot": [], "stress": []}
    for c in cases:
        answers = predictions[c.family]
        if (c.project in development or c.sample not in samples
                or c.impact not in ("low", "consequential")
                or type(c.protected) is not bool or type(c.reversible) is not bool
                or type(c.acceptable) is not tuple or set(answers) != set(ARMS)):
            raise ValueError("invalid split, stratum, labels or arms")
        ids = [c.family, c.kind, c.project, *c.acceptable,
               *(v for v in answers.values() if v is not None)]
        if any(not isinstance(v, str) or not v or v.strip() != v for v in ids):
            raise ValueError("expected nonempty IDs")
        samples[c.sample].append((c, answers))

    result = {}
    for sample, rows in samples.items():
        optional = [r for r in rows if r[0].optional]
        excluded = [r for r in rows if not r[0].optional]
        result[sample] = dict(
            optional={a: optional_report(optional, a, independent_projects)
                      if sample == "pilot" else counts(optional, a) for a in ARMS},
            outside_budget_singles={a: sum(y[a] is not None for _, y in excluded)
                                    for a in ARMS},
            outside_budget_requests=len(excluded),
            cpu_vs_lexical=paired(optional),
            paired_by_project={p: paired(part) for p, part in groups(optional, "project").items()})
    return result


def fixture():
    cases = [
        Case("a", "p1", "lookup", "pilot", "low", True, False, ("r1", "r2")),
        Case("b", "p1", "conflict", "pilot", "low", True, False, ()),
        Case("c", "p2", "lookup", "pilot", "low", True, False, ("r3",)),
        Case("d", "p2", "authority", "pilot", "low", True, True, ("r4",)),
        Case("e", "p3", "absent", "stress", "low", True, False, ()),
    ]
    outputs = [(None, "r2", None), (None, None, "r1"), (None, None, "r3"),
               (None, None, "r4"), (None, "r5", None)]
    return cases, {c.family: dict(zip(ARMS, values, strict=True))
                   for c, values in zip(cases, outputs, strict=True)}


if __name__ == "__main__":
    print(json.dumps(score(*fixture(), development_projects={"dev"}), indent=2))
