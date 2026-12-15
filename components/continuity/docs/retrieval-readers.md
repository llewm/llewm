# Selecting evidence from a fixed packet

## Protocol frozen before running the readers

Replay both [blind discovery](retrieval-blind.md) packet sets separately.
Use all 20 requests in file order for each retriever, including empty
packets. These are known development cases. Never supply the answer key,
prior predictions, model scores, hidden project records or recovery
lookups to a reader. Preserve source order. Send only the question and
up to four numbered subjects with values. Resolve selections against
the packet in code. Copy the exact reference and integer for one selection,
clarify with the whole selected set for multiple selections and abstain
for none. Reject invalid selections and count them as failures.

1. Replay the original literal reader.
2. Use simple plural normalization and the original stop list. Keep
   candidates with maximum overlap if at least two words match. Break
   partial matches by retrieval order. Keep ties when all query terms
   match. With less overlap abstain.
3. Score question and candidate pairs with the pinned MS MARCO MiniLM
   cross-encoder. Keep nonnegative logits within one logit of the best.
4. Apply the same rule to Qwen3 Reranker 0.6B yes minus no logits.
5. Ask Qwen3 0.6B to select all applicable positions jointly. Use
   greedy constrained output, a list of positions,
   including an empty list. No free text or generated values.

Use CPU only, one inference thread, Q4_K_M for both Qwen models.
Run each reader in a separate process per retriever. Measure setup,
first request including setup, nearest-rank p95 elapsed on the remaining
19, peak process RSS, and total process CPU including setup divided by
exact successes. Exclude packet reconstruction, scoring, interpreter
startup and artifact verification. Report incremental reader costs and
combined CPU using the saved retrieval runs minus a separately measured
literal reader estimate only if the original stage can be cleanly
separated. Otherwise report the original plus replacement as an explicit
double-read scenario. No new index. Screen against the prior 2 s cold,
500 ms warm and 512 MiB RSS thresholds. One first request is illustrative.

Score exact reference sets and value against the separate key. Count
wrong single answers, false clarification, missed answers, abstentions,
recoveries and regressions against literal per retriever. Repeat to check
stability. No threshold or prompt tuning on outcomes. Require all cases
correct and within budget before considering unattended use. Preserve
model-free operation. No rollout, training, paid calls or private histories.
