# Long records, Stage A protocol

Freeze the generator and SHA-256 of each split's records, questions and labels
(in that order) before running retrieval. Use separate project, task and object
vocabularies but a shared grammar. Per split, 48 answerable questions cross
four lengths, three positions and four kinds. Twelve absent objects require
escalation. Half the positive queries paraphrase object and kind. Each correct
record competes with another object and other tasks. Reject disallowed rows
and replaced parents before indexing. Positions count from the start of the
body. The random background tests dilution, not natural prose comprehension.

Compare Porter and MiniLM using a 200-character title-plus-body prefix,
full text, separate title and body, 192-token windows with 48 overlap,
individual claim lines, task-prefixed passages, hierarchical lookup and
multiple vectors or postings per parent. Use full Porter for dense whole
overflow, split long fields without dropping tails. Count input WordPieces
before special tokens. The dense guard rejects over 256 including specials.
No implicit truncation. Only prefix deliberately drops text.

Count parent recall at 20 and 5, reciprocal first correct rank, exact evidence
in a four-row 512-byte compact JSON packet and correct cited answers.
Use the same line extractor on original parents for every ranking, even prefix.
Read only matching project, task, kind and object using the frozen alias table,
otherwise defer. Score unsupported citations and missed required deferrals.
Keep parent and half-open character offsets into title + ". " + body.
Report paired packed losses vs full Porter by length and position.

Lock one dense representation on development before opening held results.
Exclude unsupported answers or missed deferrals. Maximize correct citations,
then top-five hits, then minimize index bytes and break ties by name.
Always keep full Porter. Report all arms for diagnosis. Advance no automatic
use from synthetic results. No tuning against held results in later stages.
