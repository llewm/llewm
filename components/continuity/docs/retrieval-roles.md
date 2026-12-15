# Can a reader preserve direction and accept paraphrases?

Freeze these [questions](../scripts/roles/questions.csv), [packets](../scripts/roles/notes.csv)
and [scorer-only key](../scripts/roles/key.txt) before running. Each adjacent
pair shares an ordered packet. In this fictional vocabulary overnight means
night, daytime means day, across and wide ask for width, and keeping records
means retention. Unspecified variants, either direction between two places
and conflicting values require all applicable references. No unit conversion.
These are authored diagnostic cases with known labels.

Compare three readers without tuning after scoring.

1. Reuse the [complete rule](retrieval-sufficiency.md) unchanged.
2. Also require each explicit from/to role in the question to match
   the same role in the note. Endpoints are single words. Clause order
   is free. An omitted role imposes no extra constraint.
3. Additionally rewrite only these question phrases from the previous
   [errors](retrieval-sufficiency-results.md) before matching. Change
   pixels across to pixels width, days do we keep to days retention,
   and overnight to night immediately before train, bus, coach or ferry.
   No general synonym expansion.

Reuse the sufficiency scorer and timing protocol. Count exact integer
and citation, exact clarification set and abstention separately. Report
wrong singles, false clarifications, misses, gains and losses against
complete, both correct per pair, CPU per exact and warm p95. Repeat
decisions and reverse note order to check reference stability. Report
old packets separately for regression only. Any error rules out unattended
use. No live data, training, model calls or changes to shipping behavior.
