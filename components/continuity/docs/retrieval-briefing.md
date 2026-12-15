# Deterministic retrieval briefings

The [offline prototype](../scripts/retrieval_briefing.py) assembles a
bounded JSON briefing for one synthetic task at its recorded start time.
It preserves supplied text and provenance without generating an answer.
It does not change installed Llewm behavior, use live history or require
model packages. The [ranking](retrieval-ranking.md), [local replay](retrieval-replay.md)
and [choice study](retrieval-choices.md) did not establish a reliable
benefit from specialized training. We skipped training and generated
compression. There was no teacher call or training spend.

## Try it from components/continuity

    python3 -IB scripts/retrieval_briefing.py resume --resume
    python3 -IB scripts/retrieval_briefing.py resume --resume --select J
    python3 -IB scripts/retrieval_briefing.py retry
    python3 -IB scripts/retrieval_briefing.py pressure/billing

For resume, both handoffs remain visible and unselected until a specific
reference is supplied. J selects CSV. The other checkpoint is still
historical context. For retry, the current decision supersedes I. The old
instruction can be inspected by exact reference and carries its superseded
state. A selected reference identifies a source, never permission to act.

To inspect a missing item, take the revision from the packet. This example
uses a known diagnostic term to demonstrate the mechanics.

    revision=$(python3 -IB scripts/retrieval_briefing.py pressure/billing |
      python3 -c 'import json,sys; print(json.load(sys.stdin)["revision"])')
    python3 -IB scripts/retrieval_briefing.py pressure/billing --search idempotency "$revision"
    python3 -IB scripts/retrieval_briefing.py pressure/billing --expand billing-081 "$revision"
    python3 -IB scripts/retrieval_briefing.py pressure/billing --require billing-081

Use --offset with the next_offset from a search page. Search tries all
words, then any word, over current sources. It returns up to 20 excerpts
within 8,192 bytes. Expansion returns one complete source and checks the
snapshot digest. A changed snapshot, foreign reference or invalid
correction fails closed. A digest pins content, not access rights.
The frozen loader and a second project, access and time check define scope.

## Packet contract

* Guidance, task identity, prompt, start, supplied constraint, decisions,
  checkpoint alternatives, typed attempts, verification, uncertainty,
  conflicts and explicitly required records are outside discretionary
  ranking. The command uses study guidance. The Python interface accepts
  the caller's instructions. Missing required references and mandatory
  overflow stop assembly without emitting a partial packet.
* Optional notes are whole records. The default SQLite FTS5 order is
  all terms, then partial matches, then remaining notes by reference.
  Required records never compete with notes. The discretionary cap is
  8,192 UTF-8 bytes. The prototype sets a separate 16,384-byte total
  limit, including guidance, alerts and metadata. Measurements use
  minified JSON without the terminal newline. Omission counts and a
  broader-lookup alert make the cutoff visible.
* The revision covers the entire scoped input. Under pressure each note
  keeps its exact source reference. The loader verifies the body checksum
  and exact expansion restores it. Repeating it in every optional record
  reduced initial recovery to 7/12 in a sizing check. Omitting only this
  redundant field restored 9/12.
* The optional Python interface accepts a pending ordering result with
  the same revision and a complete permutation of allowed note references.
  It waits up to 50 ms by default. A missing, offline, late, stale or
  malformed result falls back to local ordering. The assembler never
  starts a model or imports suggested prose. The deadline bounds waiting,
  not work owned by an external provider.
* Alerts distinguish omitted evidence, required confirmation, missing
  handoffs, explicit conflicts and notes lacking stronger evidence.
  The caller must identify applicable constraints and record types.
  The prototype cannot infer every conflict, assess truth or tell whether
  a relevant-looking note is sufficient. Unselected handoffs remain
  attributed to their source and must not drive an action.

## Verification and limits

    python3 -IB scripts/retrieval_briefing_test.py

The [tests](../scripts/retrieval_briefing_test.py) use disposable CLI and
MCP projects and the seven frozen v1 cases. All 16 current sources were
present, including all 13 previously required records. Exact reads matched
the scoped sources. The tests also check the product's broad search and
expansions, brief references, checkpoint authority and full built-in rules.
The synthetic CLI packets measured 730–1,502 bytes with study guidance.
No new task answer was generated or scored. The disputed pagination
constraint stays attributed. The unrelated audio handoff stays unselected.
The support case preserves the online observation and asks for verification.
These known examples are regression checks.

| Larger history | Initial required facts | Notes included | Notes omitted | Optional bytes |
|---|---:|---:|---:|---:|
| Billing | 1/2 | 23 | 78 | 8,016 |
| Editor | 1/2 | 23 | 80 | 7,915 |
| Build | 2/2 | 23 | 82 | 7,972 |
| Calendar | 1/2 | 23 | 84 | 8,191 |
| Library | 2/2 | 23 | 86 | 8,039 |
| Storage | 2/2 | 23 | 88 | 8,100 |

The larger histories deliberately label the two needed facts as ordinary
notes. Relevance labels are withheld from assembly. Queries for idempotency,
composition and scheduler recovered all three misses by exact expansion.
Those terms were chosen with knowledge of the fixtures. This demonstrates
recoverability, not automatic discovery. The first pass still fails the
complete-coverage target. No rollout, agent task-success claim or cost
saving follows from these tests.
