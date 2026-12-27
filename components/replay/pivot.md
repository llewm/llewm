# Recovering a change of direction from an ordinary update

The user introduced Book Library during Reading together and the agent
recommended doing it first. Everything after that recommendation in
[this experiment](pivot.py) is scripted. In particular, the catalog,
decision to adopt the recommendation, rationale and acceptance criteria
are synthetic. No Wit records were changed.

The user idea and the priority recommendation have different authors.
The first update records both, together with the adopted order and why.
The library starts independently. Moving it to a shared catalog preserves
its outcome. A later split sends book selection to the library and keeps
cursor checks under reading. A catalog picker replaces selection. Completing
the picker and the catalog still leaves cursor checks open.

## What a new reader recovered

On December 27, 2026, the [three identity indexes](identity.md) replayed
each prefix from serialized requests. Each recovered the two correct sets
of outstanding work after every step. Walking backwards from each current
address, including completed ones, found its original obligation in every
case. The library did not acquire reading as a parent simply because the
idea arose there.

| Index | Forward link traversals over six fresh reads | Writes | Argument tokens |
|---|---:|---:|---:|
| Revision-qualified | 25 | 6 | 221 |
| Location | 16 | 6 | 221 |
| Stable across moves | 11 | 6 | 221 |

Traversals exclude index reconstruction and reverse lookup. They do not
measure latency. All three indexes accepted the same two bad histories.

* Removing the decision and attribution saved 34 tokens. All six reads
  still recovered the right work, and none recovered why it had changed.
* Reporting the split as a move saved five tokens. Four of six reads lost
  the cursor check, starting with the split.

## What the client can supply

With the right source selected and exact base revisions already available,
the prototype expanded six shorter submissions into the identical six
requests for **124 argument tokens**. It required a positive whole-move
confirmation or an explicit split and refused a known pending pivot with
no decision. Tests also reject absent selection and a stale destination.
A falsely confirmed move, a wrong selection at the same revision or a
priority change the client never learned about can still escape.

These are o200k_base counts of compact JSON arguments. They exclude client
context, framing, retries and questions. There was no model or production
checkpoint write. The experiment supports testing this interaction with
real users before choosing storage. Stable keys alone saved no output.

Run with the [baseline environment](state_cost.md) from the repository root.

```sh
python3 -IB components/replay/pivot.py
python3 -IB -m unittest discover -s components/replay
```
