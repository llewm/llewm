# When does returning a reference pay?

Attach short references to long evidence identifiers already needed by a reader.
Sending additional prior fields solely for copying lost money in every scenario
below. The larger opportunity is to avoid generating the same draft twice if
the client actually resends it.

## Offline comparison

On 2026-12-19 at 5bfea8f9, use the [recording study](recording.md) window
and its direct, strictly earlier, same-task predecessor rule. From the Git
root run the following with Python 3.14.10, tiktoken 0.14.0 and the public
o200k_base vocabulary cached locally. The tokenizer may fetch that vocabulary
on first use. The database is read only. Only aggregates leave memory.

```sh
python3 -IB components/replay/reference_cost.py
python3 -IB -m unittest discover -s components/replay
```

Count compact UTF-8 JSON for 892 reconstructed writes containing the fields
shared by stored checkpoints and CheckpointInput. Exclude generated metadata
and options unavailable in the payload. This gives 403,131 tokens. For 527
linked writes, offer numbered values from the parent. Count instructions on
every nonempty offer. Substitute a typed object such as `{"ref":"E5"}` only
for an exact match in the corresponding field. Preserve order, duplicates
and literal strings. Every expanded object equaled the original. The replay
assumes perfect selection and cannot measure accidental acceptance.

Use five fresh input tokens per output token as a scenario. Positive net
saves fresh input equivalents. Full cost includes sending the entire table.
Marginal cost subtracts the cost of the same values as an unlabeled JSON
list, assuming the reader already needs them. Evidence values here are
citation strings, not source bodies. Verification entries are prose.

| Offers | Returned / offered | Output saved | Full input | Extra input | Full net | Marginal net |
|---|---:|---:|---:|---:|---:|---:|
| Title | 497 / 527 | 1,209 | 15,073 | 10,013 | −9,028 | −3,968 |
| Evidence identifiers | 585 / 1,595 | 6,505 | 42,328 | 12,657 | −9,803 | +19,868 |
| Verification statements | 26 / 1,194 | 546 | 59,865 | 11,742 | −57,135 | −9,012 |
| Combined | 1,108 / 3,316 | 8,260 | 99,774 | 18,380 | −58,474 | +22,920 |

The existing usage ledger recorded 23,311 Codex requests in this window.
Across 150 overlapping session IDs, 679 reconstructed checkpoint writes
totaled 313,539 tokens against 9,510,907 reported output tokens including
reasoning. The resulting 3.30% comparison is for scale only. Coverage,
serialization and session boundaries can differ. A script might assemble
a write locally, or a model could generate it repeatedly. This cannot split
code generation from administration, measure all Llewm traffic or establish
provider charges.

## What if the model asks for E5?

Count an extra generated `{"get":"E5"}` and the returned keyed value before
the same final write. Across 585 evidence uses, recovering every value once
would cost 29,960 input equivalents before additional turn costs. With
uniform misses, divide 19,868 by that total plus 585 times the additional
cost per lookup. Break-even is 66.3% with zero overhead, 13.5% with 200
extra equivalents and 1.66% with 2,000. At 2,000 one miss costs roughly
60 average uses’ worth of net savings. Measure context processing, cache
reads, reasoning and tool overhead locally before relying on these scenarios.
A returned reference indicates selection. It establishes neither a provider
cache hit nor the model's ability to recall the content later.

## Preview reuse

If every draft were generated twice unchanged, substituting a 32-hex draft
handle for the second payload would avoid 383,055 output tokens across
892 saves at 29,888 added input tokens for instructions and handles. This
is a hypothetical ceiling for this workload. First check whether a client
already reuses an in-memory object or file. That path saves the second
generation without introducing handles. No assumption about actual preview
frequency enters the alias results.

For a future live trial, bind each immutable table to project, session, task,
exact predecessor and packet. Never recycle an alias in a scope. Resolve
locally, reject stale or unknown bindings, offer bounded explicit lookup
and keep the literal write path. Require author selection and rerun normal
validation, redaction, lease and tip checks on the expanded write. Keep
dry runs free of persistent side effects. Measure actual usage per verified
save and compare recovery fidelity and errors before changing defaults.
