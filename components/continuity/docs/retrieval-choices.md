# Choosing a saved handoff

**Offer a short list when the user can recognize the alternatives.**
Preserve a way to describe another task, ask for a date or version when
the visible entries look alike, and expand the chosen checkpoint by exact ID.
For loosely worded action requests, start with a clarifying question if the
available choices have weak evidence. A single text match can still identify
the wrong task. This study changes no automatic selection behavior.

## Scripted comparison

Nine new scenarios used disposable Git projects with the installed
192dab67 binary and the real MCP checkpoint tool. Six had a specific
target. Three called for abstention. Each method ran 20 times per scenario
in alternating order. All 360 exchanges were stable within each fixture.
Counts below take one exchange per case. Human answers are scripted, so
the results measure the protocol and cannot establish human preference,
time saved or error rates.

| Measure across nine cases | Clarify first | Offer choices first |
|---|---:|---:|
| Intended checkpoints verified | 5/6 | 6/6 |
| Correct abstentions on negative cases | 3/3 | 3/3 |
| Wrong handoffs accepted | 0 | 0 |
| Reply rounds | 15 | 12 |
| Tool calls | 15 | 21 |
| Tool payload bytes, including expansion | 9,409 | 15,109 |
| Exact expansion bytes within that total | 4,706 | 5,493 |
| Question bytes | 968 | 1,865 |
| Reply bytes | 97 | 50 |
| Total bytes | 10,474 | 17,024 |

For the five cases both methods recovered, choices used 7 reply rounds
and 10,526 bytes versus 10 rounds and 7,406 bytes for clarification.
Both spent 3,922 bytes on exact expansion in that subset. The remaining
difference comes from search results and dialogue. The one additional
success depended on a scripted reader recognizing a displayed word while
using a paraphrase in free text.

| Scenario | Clarify first | Choices first | Clarify / choices p95 ms |
|---|---|---|---:|
| Similar titles | Exact | Exact | 1.50 / 1.78 |
| Active fork and original | Exact | Exact | 1.85 / 1.67 |
| Explicitly older version | Exact | Exact | 1.69 / 1.83 |
| Target beyond three results | Exact | Exact after fallback | 2.79 / 3.62 |
| Indistinguishable excerpts | Exact | Exact after fallback | 2.79 / 4.22 |
| Paraphrased clue | Abstain | Exact | 1.02 / 1.69 |
| Wrong single match | Rejected | Rejected | 2.18 / 3.81 |
| Missing task | Abstain | Abstain | 1.24 / 1.65 |
| Unresolved ambiguity | Abstain | Abstain | 0.96 / 1.98 |

**Clarify first** asks for a distinguishing phrase and performs a literal
checkpoint search. A unique hit without another results page gets an exact
read followed by confirmation using the excerpt and next action. Multiple
matches or no matches end the trial unresolved.

**Choices first** searches the initial phrase and lists up to three dated
titles with at most 160 excerpt characters each. A reader who recognizes
a cue in exactly one visible item replies with its number. This counts as
explicit selection. Otherwise the reader supplies the same free-text clue
in that turn, and the clarification lookup and confirmation rules apply.
This design gives explicit selection a one-round advantage when recognition
works. No user was timed. The simulated reader can also reject a misleading
confirmation. Mistaken clicks and arbitrary natural-language replies were
not tested.

The harness binds the number to the original search result ID. It checks
the expanded ID, time, authority and truncation, then verifies the selected
title, summary and next action against the fixture. The fork was created by
an actual task lifecycle transition. The older version test verifies a
historical read only. Neither path resumes work or acts on saved text.

Bytes count minified UTF-8 tool names, arguments and structured content
plus question and reply text. The common initial request, transport framing
and duplicate text rendering are excluded. Time includes local MCP calls,
scripted responses and checks through selection, excluding fixture creation,
server startup, external scoring, model inference and any human wait. P95
is observation 19 of 20 per case and method.

## Historical coverage check

On the [routing replay](retrieval-routing.md), limit the ranked list to
three distinct tasks before packing action previews. Keep the query source
hidden and the 8,192-byte cap. The broader search finds both words first,
then allows either word. Entries count targets present within the list.

| Query | Strict three | Broader three | Broader up to 20 |
|---|---:|---:|---:|
| Original title | 12/15 | 12/15 | 14/15 |
| Original action | 4/15 | 5/15 | 8/15 |
| Later title | 3/3 | 3/3 | 3/3 |
| Later action | 0/3 | 1/3 | 2/3 |

These are proxy queries on the same historical sample, with later sessions
sharing tasks. They measure availability only. This ranking uses latest
task previews and differs from the literal search and summary excerpts in
the synthetic MCP test. No private choices were shown to anyone. A
latest-only list cannot address explicitly older versions. Preserve a
separate historical lookup. Neither experiment justifies training a model
or automatically choosing a task.

## Reproduce

Run from components/continuity with Git and llewm on PATH. The [fixture
runner](../scripts/retrieval_choices.py) creates only synthetic projects.
Compare its JSON lines with the [recorded results](../scripts/retrieval_choices_results.jsonl).
Timestamps can vary in length and local timings vary.

    python3 -IB scripts/retrieval_choices_test.py
    python3 -IB scripts/retrieval_choices.py
    python3 -IB scripts/retrieval_routing_test.py

For an authorized local replay, follow the linked routing study and read
the split_three and fallback_three counts. Its raw evidence stays local.
