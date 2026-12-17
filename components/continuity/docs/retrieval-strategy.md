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

## Development lock

Field-aware fusion is the sole challenger to full Porter on held data.
It recovered 108/108 development positives with no unsafe answer or missed
escalation. All seven methods will still be reported. The field method adds
a typed keyword and weights the kind column fivefold. Its fallback retains
that keyword and weighting. Both simulated faults occur on similarity queries,
so 24 of its successes used the field-aware lexical path alone.

## Results

Field-aware fusion answered 105 of 108 held positives. The three missed
questions needed both versions of a changed decision. All methods deferred
on all 36 required reviews per split, with zero unsupported answers. Each
model path fell back on all 24 injected faults. This simulates exceptions
at query time with an already built index. It does not exercise cancellation
or startup without weights. Porter works without the optional runtime.

A post-hoc check explains much of the apparent gain over 33/108 for plain
Porter. Adding the supplied kind and its weight alone reached 96/108 on
each split. Following the explicit replacement link for changes then reached
108/108 on each, with a 32,768-byte index and no inference. Held query CPU
was 29 ms total and p95 was 0.34 ms. These two checks used exposed labels
for diagnosis and cannot replace the locked challenger. Test typed lexical
lookup with links on fresh cases before attributing the gain to an encoder.

The tables show paired gains and losses relative to the previous row.
Calls count query inference batches. Index bytes include serialized FTS and
raw embeddings, excluding model files and source records. CPU excludes setup.
Peak resident memory covers the worker. Timings are single runs under load.

### dev

    arm correct gains losses unsafe missed calls fallback index setup_s bytes cpu_s p95_ms peak_KiB
    porter 32 0 0 0 0 0 0 32768 0.001 40848 0.014 0.188 21288
    dense 84 52 0 0 0 60 24 143360 0.788 43964 0.278 7.206 114100
    fusion 66 0 18 0 0 60 24 143360 0.586 44160 0.237 5.075 114392
    fields 108 42 0 0 0 60 24 143360 0.571 43543 0.224 4.194 115496
    traverse 84 0 24 0 0 60 24 143360 0.631 35500 0.329 8.463 117032
    rerank 60 0 24 0 0 120 24 143360 0.889 43976 1.835 46.662 147724
    route 82 24 2 0 0 12 24 143360 0.838 37892 0.109 7.795 115480
    Selected fields

### held

    arm correct gains losses unsafe missed calls fallback index setup_s bytes cpu_s p95_ms peak_KiB
    porter 33 0 0 0 0 0 0 32768 0.001 40836 0.016 0.262 21716
    dense 81 48 0 0 0 60 24 143360 0.924 43668 0.358 9.616 115444
    fusion 60 0 21 0 0 60 24 143360 0.863 44302 0.251 4.734 116128
    fields 105 45 0 0 0 60 24 143360 0.663 43408 0.267 4.925 115844
    traverse 84 3 24 0 0 60 24 143360 0.818 35448 0.258 4.777 115704
    rerank 64 0 20 0 0 120 24 143360 1.115 43532 2.333 66.522 147876
    route 82 20 2 0 0 12 24 143360 0.928 37770 0.062 3.944 115724

## Interpretation and reproduction

Every method takes the same direct path for IDs. For the others, use
query-only Porter, MiniLM over kind and body, reciprocal rank fusion at
60, field-weighted fusion, dense top-four with scoped link expansion,
fusion with cross-encoder reranking, or direct typed lookup with fusion
for similarity only. The reader accepts only the requested kind and checks
the replacement relationship. Each task has just one item of each kind.
The router has privileged structured input, and the same keywords recur
across families. Synthetic safety results provide no deployment guarantee.

Run from the component using the [pinned CPU files](retrieval-ranking.md)
in one folder. Use a fresh output directory, set OPENBLAS_NUM_THREADS and
RAYON_NUM_THREADS to one and run development before held. For the two
exploratory methods, run typed and linked separately and compare their
answers against fixture(split)[2]. Porter, typed and linked need no models.

    python3 -IB scripts/retrieval_strategy_test.py
    for arm in porter dense fusion fields traverse rerank route; do
        python3 -IB scripts/retrieval_strategy.py "$split" "$arm" "$models" > "$out/$split-$arm.json"
    done
    python3 -IB scripts/retrieval_strategy.py "$split" score "$out"
