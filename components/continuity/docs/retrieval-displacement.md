# How much discovery can stay local?

Reuse the [24 regression requests](retrieval-pretrained.md). This session's
agent read the questions and all eligible notes in one batch, then recorded
[direct decisions](../scripts/pretrained/direct.txt) before opening the key.
Each line gives a citation and integer, two alternatives for clarification,
or a dash for abstention. The agent had seen previous reports including
examples and aggregate totals. This is an exposed diagnostic.

Compare direct decisions with two local passes. Start with full Porter
and the same 512-byte packet. Require at least two distinct content terms
and all of them on one subject. On failure try the existing pretrained
query synonyms and roles rewrites, also permitting matches across subject,
rationale and evidence within one row. Require a subject hit on recovery.
Verify uniqueness against the entire eligible index using the same match
rule and require the original row in the packet. Escalate all other cases
to the recorded direct decision. Never infer absence from a short packet.

Report exact outcomes by class, wrong local decisions, unresolved cases,
paired gains and losses, local CPU and evidence bytes. Count agent decisions
separately from calls. Compare independent full-history delivery per request
and a shared batch. Any error rules out unattended use.
