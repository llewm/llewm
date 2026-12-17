# Offline retrieval strategy protocol

Use independent development and held families from retrieval_strategy_cases.py.
The freeze lists hashes for rows, requests and labels. Each split has 12 tasks
in three projects. Test six supplied intents, including exact historical IDs
and paired before/after evidence. Never use the current head to answer an
exact historical request. Treat intent, scope and ambiguous resolution as
provided inputs. This does not measure intent classification.

Compare full Porter, MiniLM, reciprocal rank fusion, fusion with separate
kind and body matches, dense search with typed link traversal, cross-encoder
reranking and a router. For all strategies, apply scope, access and replacement
before candidate selection. Permit old evidence for explicit history only.
Always preserve mandatory guidance, authority and exact expansion references.
Withhold on ambiguity, denied references and mandatory overflow. Inject model
unavailability and timeout, falling back to Porter. Use two candidate slots
in the final reader, four before reranking and 512 serialized bytes.
Require all requested references and defer on incomplete support.
No automatic use. Exclude any unsafe answer, scope violation or missed
escalation. Select the most complete development method, breaking ties by
fewer inference calls, then smaller index, then name. Keep Porter as control.
Lock before scoring held requests. Report paired gains and losses, costs and
failures. Synthetic coverage cannot approve rollout or substitute for replay.
