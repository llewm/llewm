# Retrieval with richer synthetic notes

Freeze 24 authored questions and a separate reference key before scoring.
Use the [blind protocol](retrieval-blind.md) unchanged for project A,
replacement filtering, packet packing, literal reader and exact scoring.
Keep mandatory context outside ranking. Expand each selected reference
to its original row. No private history, training or product integration.

Run subject Porter and MiniLM controls on this same history. Then compare
MiniLM cosine over subject, rationale and evidence separately (weights
2:1:1), concatenated text in that order, and best matching field chunk.
Pool chunks by reference before packing. Include full text Porter and fuse
its ranks with whole MiniLM by reciprocal rank sum (constant 60, one-based,
all hits). Finally append local synonyms to the whole MiniLM query only
(bus shuttle, picture photo, outbound export, inbound import, midnight night,
morning day, wide width, tall height, long minutes). Use ascending reference
for ties. Values and metadata travel with notes but stay out of search.

Report complete citation sets, extra references, exact by class, wrong
singles, inexact clarification, missed by abstention and paired changes
against subject MiniLM. Measure setup and query CPU, warm elapsed p95
and process peak RSS separately. Any miss rules out unattended use.
