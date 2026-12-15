# When does a note support an answer?

The [reader comparison](retrieval-readers.md) exposed three different errors.
A reader added an invoice citation to a receipt answer (8), chose one
page type without asking (16), and substituted another medium for missing
audio evidence (17). Can a cheap check prevent these errors while keeping
the reader's correct answers?

## Frozen design

Use [16 ordered packets](../scripts/sufficiency/notes.csv) with
[two questions each](../scripts/sufficiency/questions.csv). Hold every
packet fixed across readers and within each pair. The workspace is A.
Only current records there can support an answer. No unit conversions
or inferred units. A conflict or unspecified variant requires clarification
with all applicable references. One answer needs its exact integer and
reference. Missing evidence requires abstention. Only the scorer opens
the [line-aligned key](../scripts/sufficiency/key.txt). The author knows
these examples. They are a diagnostic, not an independent sample.

Compare three deterministic rules without tuning.

1. Replay order + plurals from the previous study unchanged. This
   deliberately exposes a subject-only reader to mixed metadata.
2. Apply the same rule only to current A records.
3. On the same eligible records require every normalized content word
   of the question in one subject. Keep all complete matches. Use the
   existing plural and stop rules without synonyms or special cases.

Test object, action, explicit units, project, replacement and proposal
status, ambiguity, conflicting claims, direction and paraphrase. Metadata
is given. Retrieval, authority inference and recovery are out of scope.
Never merge facts across notes. Copy values only for unique selections.

Report exact totals by class, incorrect singles, false clarifications,
missed by abstention, changes from rule 1 and pairs with both correct.
Measure reader process CPU per exact outcome across all requests and
nearest-rank p95 elapsed per request on 1000 passes after the first,
excluding imports, input, scoring and output. Repeat independently for
decision stability. Reject unattended use on any error. No model, private
history, live behavior changes or paid calls.
