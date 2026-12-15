# Discovery from a request alone

## Frozen comparison

Use the [20 requests](../scripts/blind/requests.txt) once against the
[shared history](../scripts/blind/notes.csv). The author knows the cases.
Only a separate scorer opens the line-aligned [key](../scripts/blind/answers.txt).
One reference requires its integer and exact citation. Two require
clarification with both citations. A dash requires abstention. Project A
is the workspace boundary. Exclude other projects and replaced notes
before indexing. No scoped identifiers, query hints, retries or training.
Keep [known-module results](retrieval-economics.md) separate.

Compare SQLite FTS5 Porter BM25 (OR of distinct content words) with
stock [MiniLM](retrieval-ranking.md) cosine similarity on subjects.
Break ties by ascending reference. Give the same reader up to four whole
current notes within 512 minified UTF-8 JSON bytes including references,
project, replacement links and values. No similarity scores reach it.
Lowercase ASCII words and drop common function words. Require at least
two distinct query words in the subject. Use all ties for most matches.
Return the value for a unique winner, clarify ties and otherwise abstain.

Report full citation coverage on supported and ambiguous requests,
exact outcomes by class, wrong values or citations, packet bytes and
setup plus query CPU per exact outcome across all attempts. Reject any
arm with a wrong answer or missed case for unattended use. Compare
coverage separately because this literal reader can discard a paraphrase
even when ranking succeeds. No inference about billed costs or real users.
