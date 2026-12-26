"""Offline adapter experiment. No routing or writes to Continuity."""
from collections import Counter
from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_cost import progress_rows, run, wire


@dataclass(frozen=True)
class Target:
    id: str
    base_revision: int
    item_id: str

    def __post_init__(self):
        if (not isinstance(self.id, str) or not self.id.strip()
                or not isinstance(self.item_id, str) or not self.item_id.strip()
                or type(self.base_revision) is not int or self.base_revision < 1):
            raise ValueError("missing plan, revision or item")


@dataclass(frozen=True)
class Selection:
    project: str
    session: str
    task: str
    tip: str
    target: Target | None
    standalone: bool = False

    def __post_init__(self):
        if not all(isinstance(k, str) and k.strip()
                   for k in (self.project, self.session, self.task, self.tip)):
            raise ValueError("missing task context")
        if not (self.target is None and self.standalone is True or
                isinstance(self.target, Target) and self.standalone is False):
            raise ValueError("choose a plan item or explicitly select standalone work")

    @classmethod
    def restore(cls, raw):
        data = json.loads(raw)
        if data["target"] is not None:
            data["target"] = Target(**data["target"])
        return cls(**data)

    def preview(self, current, checkpoint, progress, *, creator, model, open_phases):
        """Expand against independently supplied current scope. Never retarget."""
        if current != self:
            raise ValueError("selection changed, refresh before proceeding")
        if checkpoint.get("status") == "completed" and open_phases:
            raise ValueError("remaining phases require an explicit scope decision")
        binding = dict(task_id=self.task, session_id=self.session,
                       predecessor_checkpoint_id=self.tip)
        if binding.keys() & checkpoint.keys():
            raise ValueError("checkpoint overrides selection")
        if self.standalone:
            if progress is not None:
                raise ValueError("standalone work has no progress target")
            return {**binding, **checkpoint}, None
        return {**binding, **checkpoint}, expand(self.target, progress, creator, model)


def expand(target, delta, creator, model):
    if delta and "item_id" in delta:
        if delta["item_id"] != target.item_id:
            raise ValueError("item conflicts with selection")
        delta = {k: v for k, v in delta.items() if k != "item_id"}
    if (not creator or not model or not delta
            or delta.keys() - {"status", "progress_note", "evidence_refs"}):
        raise ValueError("expected an attributed progress delta")
    if delta.get("status") == "superseded":
        raise ValueError("scope changes require review")
    return dict(id=target.id, base_revision=target.base_revision, creator=creator,
                model=model, status="proposed", progress=dict(item_id=target.item_id, **delta))


def remaining(origin, links, completed):
    """Trace reviewed parts. Each split must retain every part explicitly."""
    def walk(item, path):
        if item in path:
            raise ValueError("cyclic transfer")
        if item not in links:
            return set() if item in completed else {item}
        parts = links[item]
        if item in completed or not parts or len(set(parts)) != len(parts):
            raise ValueError("conflicting disposition")
        return set().union(*(walk(part, path | {item}) for part in parts))

    return walk(origin, set())


def compare(rows, count):
    """One simulated client. Only a successful write can advance its cached revision."""
    totals = Counter()
    cached = None
    for task, envelope, progress in rows:
        if progress is None:
            cached = None
            totals["excluded"] += 1
            continue
        target = Target(envelope["id"], envelope["base_revision"], progress["item_id"])
        delta = {k: v for k, v in progress.items() if k != "item_id"}
        original = dict(envelope, progress=progress)
        identity = (task, envelope["creator"], envelope["model"])
        hit = cached == (identity, target)
        selected = cached[1] if hit else target
        for payload in (delta, progress):
            if expand(selected, payload, envelope["creator"], envelope["model"]) != original:
                raise ValueError("progress expansion mismatch")
        initial = dict(select=asdict(target), progress=delta)
        flat = {**asdict(target), **delta}
        if expand(Target(flat["id"], flat["base_revision"], flat["item_id"]),
                  {k: v for k, v in flat.items() if k not in ("id", "base_revision")},
                  envelope["creator"], envelope["model"]) != original:
            raise ValueError("flat expansion mismatch")
        # Keep a visible item ID on cache hits. It is a guard against
        # unnoticed item switches, not an alternate routing instruction.
        cost = count(wire(delta))
        setup = 0 if hit else count(wire({"select": asdict(target)}))
        totals.update(writes=1, reused=int(hit), selections=int(not hit),
                      existing=count(wire(original)), warm=cost,
                      retain_item=count(wire(progress)),
                      inline=cost if hit else count(wire(initial)),
                      flat_cold=count(wire(flat)), flat_guarded=count(wire(progress if hit else flat)),
                      guarded=count(wire(progress if hit else initial)),
                      separate=cost + setup, cold=count(wire(initial)),
                      selection_input=0 if hit else count(wire({"selected": asdict(target)})))
        # Only model an exact receipt for this change. Never follow another
        # agent's revision or infer a target from the next matching commit.
        cached = None if progress.get("status") == "completed" else (
            identity, replace(selected, base_revision=selected.base_revision + 1))
    return dict(totals)


def measure(db, count):
    return compare(progress_rows(db), count)


if __name__ == "__main__":
    run(measure)
