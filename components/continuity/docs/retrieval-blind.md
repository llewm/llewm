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

## Results

Protocol frozen in 99646b14. Both methods solved the same 12 of 20
requests. Neither passed the unattended use criterion. MiniLM supplied
all required citations on three additional questions, but the reader
abstained on all three.

| Method | All required refs | Exact value + ref | Clarified correctly | Abstained correctly | Wrong integer answers |
|---|---:|---:|---:|---:|---:|
| Porter BM25 | 14/17 | 7/14 | 3/3 | 2/3 | 0 |
| MiniLM | 17/17 | 7/14 | 3/3 | 2/3 | 0 |

For the picture size request, MiniLM ranked photo upload size first.
The reader found fewer than two matching words and abstained. A similar
abstention followed for failed logins and the interval between invoice emails.
Both methods also lost two answers to abstention and two to ties. In
particular, the reader matched both invoice retry count and interval
when asked how many times to retry. On audio upload size the only
answer belonged to another project. Both readers instead offered
irrelevant photo and video citations. Zero wrong integers hides that error.

| Method | Total packet bytes | Setup CPU ms | Query + reader CPU ms, all 20 | CPU ms per success including setup |
|---|---:|---:|---:|---:|
| Porter BM25 | 5,745 | 0.39 | 1.32 | 0.14 |
| MiniLM | 7,585 | 311.06 | 72.35 | 31.95 |

One local CPU sample per method includes index construction and, for
MiniLM, model hash checks, imports, loading and encoding. Common input
loading, opening the in-memory SQLite connection, scoring and writing
observations are excluded. The 512-byte limit is a ceiling. FTS may
return fewer than four hits. These short English subjects and a reader
based on literal overlap favor lexical matches. The three extra hits
justify testing a reader that can interpret them separately from further
ranking changes. This run gives no estimate of agent time saved.

## Reproduction

From components/continuity, inspect the [first observations](../scripts/blind/results.jsonl)
and run the model-free checks. The scorer reports exact counts in order
of expected references (zero, one, two) and one-based missed requests.

    python3 -IB scripts/retrieval_blind_score.py
    python3 -IB scripts/retrieval_blind_test.py

Use the pinned CPU environment from [ranking](retrieval-ranking.md)
with only the sentence-transformers files. Run offline. The runner
writes JSON lines to stdout. A second run matched the first in packet
bytes, ordered references and answers for all 40 trials. The cases are
now regression fixtures.

    OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 python3 -IB scripts/retrieval_blind.py /path/to/model-directory
