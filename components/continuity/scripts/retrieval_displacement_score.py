"""Replay a fixed agent decision only when local verification defers."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_displacement import DATA, history, run
from retrieval_rank import encode


def decision(line, notes, direct=False):
    if line == "-":
        return [], None
    refs = line.split()
    value = None
    if direct and len(refs) == 2 and refs[1].isdigit():
        value = int(refs.pop())
    if (len(set(refs)) != len(refs) or not set(refs) <= notes.keys()
            or len(refs) not in (1, 2) or (direct and len(refs) == 1 and value is None)):
        raise ValueError(line)
    if not direct and len(refs) == 1:
        value = notes[refs[0]]["value"]
    return sorted(refs), value


def report(local, direct, key):
    exact = [0, 0, 0]
    accepted, wrong, deferred, gains, losses = [], [], [[], [], []], [], []
    for i, (candidate, agent, expected) in enumerate(zip(local, direct, key, strict=True), 1):
        kind = len(expected[0])
        if candidate is None:
            deferred[kind].append(i)
        else:
            accepted.append(i)
            if candidate != expected:
                wrong.append(i)
        final = agent if candidate is None else candidate
        exact[kind] += final == expected
        if final != agent and expected in (agent, final):
            (gains if expected == final else losses).append(i)
    return dict(exact=exact, accepted=accepted, wrong=wrong, deferred=deferred,
                gains=gains, losses=losses)


if __name__ == "__main__":
    runs = [run(False), run(True)]
    notes = history(data=DATA)
    direct = [decision(s, notes, True) for s in (DATA / "direct.txt").read_text().splitlines()]
    key = [decision(s, notes) for s in (DATA / "answers.txt").read_text().splitlines()]
    size = len(encode(list(notes.values())))
    print("direct", report([None]*len(key), direct, key), "bytes", size, size*len(key))
    for name, (setup, trials) in zip(("subject", "recovery"), runs):
        answers, sizes, cpu = zip(*trials)
        stats = report(answers, direct, key)
        remaining = len(key) - len(stats["accepted"])
        print(name, stats, "agent bytes", size*remaining, "packet bytes", sum(sizes),
              "setup/query ms", setup/1e6, sum(cpu)/1e6)
