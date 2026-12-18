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

## Measurement details

The [historical replay](retrieval-replay.md) used the first 200 characters
of title, punctuation and body for model ranking. Here prefix applies the
same cut to each engine. Full Porter indexes all text. Dense full alternates
the native and overflow Porter lists starting with native. This is a mixed
fallback measurement. The per-field variant uses separate title and body
postings, splitting oversized dense bodies at 192 tokens without overlap.
Context adds the title to overlapping body windows. Claims use a deterministic
line parser. Tree restricts claim matches to the explicit project and task
before taking parents, implemented as a filter on globally scored postings.
Multi keeps separate title and claim entries. Best posting determines parent
order. The reader can recover an unindexed line after parent retrieval.
It knows the alias table and exact scope. Source offsets are Unicode character
indices. All test text is ASCII.

The MiniLM tokenizer audit counted 223,200 content tokens per split and
378 query tokens including special tokens. Each input adds CLS and SEP.
The table gives dense build inputs, total tokens including specials, and
longest input. Only prefix differs between development and held.

| Representation | Inputs | Tokens | Maximum |
|---|---:|---:|---:|
| Prefix dev / held | 96 | 3741 / 3736 | 42 / 41 |
| Full within limit | 48 | 7296 | 252 |
| Fields | 1296 | 225696 | 248 |
| Windows | 1584 | 297792 | 194 |
| Claims or tree | 96 | 672 | 7 |
| Context | 1584 | 303744 | 198 |
| Multi | 192 | 1152 | 7 |

Prefix omitted 1,211,208 and 1,211,129 characters respectively across
96 parents per split. Dense full routed 48 overflows to Porter per split.
Fields split 48 long bodies. No tokenizer truncation occurred. Claims and
tree omit background and title from embeddings, multi omits background.
Eligibility removed 48 disallowed and 48 superseded records per split.

Run on Linux i5-1240P, Python 3.14.10, SQLite 3.55.0, NumPy 2.5.5,
tokenizers 0.23.3 and ONNX Runtime 1.32.0. Each worker used one CPU thread
for inference. Other workers and Go tests overlapped. Single-run timings
describe cost under load and cannot resolve small differences.

## Reproduction

Use [pinned MiniLM files](retrieval-ranking.md) and a new empty output
directory. Set models, out and split (dev first, then held). Keep the two
model files under their sentence-transformers names. The first comparison
can run without models using only the fts loop and standard Python with FTS5.

    export OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
    MINILM_DIR="$models" python3 -IB scripts/retrieval_long_test.py
    for engine in fts dense; do
        folder=-
        if [ "$engine" = dense ]; then folder="$models"; fi
        for arm in prefix full fields windows claims context tree multi; do
            python3 -IB scripts/retrieval_long.py "$split" "$folder" "$arm" > "$out/$split-$engine-$arm.json"
        done
    done
    python3 -IB scripts/retrieval_long_score.py "$out" "$split"

## Development lock

MiniLM tree recovered 48 of 48 on development with no safety exclusions.
The next best dense methods recovered 27. Lock tree for encoder comparisons and retain full
Porter. Use the same scope filter and claim text at both the 256 and 512
limits. The supplied project and task make this a scoped lookup test.

## Results and interpretation

MiniLM tree packed all 48 held answers, compared with 30 for full Porter
and 23 for MiniLM prefix. All 12 absent requests deferred in every run.
Moving from prefix to mixed whole-record retrieval left the same total
for MiniLM. Context windows reached 30 but exchanged nine wins for nine
losses against full Porter. Their index took about 207 CPU seconds to
build under load. The scoped claim index took 1.4 CPU seconds.

**The advantage is conditional on scope and language.** Tree restricts the
competition to eight parents. MiniLM always returns candidates, including
on paraphrases where the scoped Porter query has no matches. After scoring,
I reused the reader's finite alias table before Porter tree retrieval.
That diagnostic got every held answer at rank one with a 27,505-byte index.
This benchmark cannot establish that a model adds value over well-structured
lexical lookup. Test unknown aliases, missing scope and competing claims
of the same kind in fresh cases. Keep the model-free path and make no
runtime change. See the independent [strategy study](retrieval-strategy.md).

## Stage B encoder comparison

Nomic placed the correct source first most often on held questions.
Its one missing citation came from the paraphrased next action at the
end of an 8,000-token record. The source ranked fifth and the packet
held four rows. The other encoders packed all 48 answers. All four
deferred on all 12 absent requests and produced zero unsupported answers.

| Encoder | Dev first | Dev packed | Held first | Held packed |
|---|---:|---:|---:|---:|
| MiniLM | 40 | 48 | 35 | 48 |
| BGE-small | 37 | 48 | 38 | 48 |
| E5-small | 37 | 48 | 41 | 48 |
| Nomic | 39 | 48 | 44 | 47 |

Nomic became available after initial scoring. This follow-up kept the
frozen split, representation, reader and budgets. Replaying the previous
three scoped encoders and full Porter reproduced their quality metrics.
Nomic's 768-dimensional index took 297,841 bytes on held data versus
150,385 for each 384-dimensional alternative. The small differences in
quality and the reversal in first-place order across splits give little
basis to select one encoder. The longer context limits never changed
visible evidence on these short claims.

MiniLM uses the pinned all-MiniLM-L6-v2 quint8 AVX2 model and tokenizer
from the ranking study, masked mean pooling, L2 normalization, no prompts
and a 256-token sentence limit. BGE uses BAAI/bge-small-en-v1.5 exported
for Transformers.js, per-channel reduced-range QInt8 weights, CLS pooling
and L2 normalization. The exact local export and tokenizer are pinned by
SHA-256 in retrieval_long_encoders.py. Upstream export revision was unavailable.
BGE adds only the query prefix `Represent this sentence for searching relevant passages: `
and uses CLS and SEP. Equal-content and native-limit runs used identical
claims, 1,586 tokens including the eight-record update and queries per
split. No BGE input exceeded 15 tokens. Raising the limit from 256 to 512
therefore tested no additional content. E5-small-v2 uses the qint8 AVX512 VNNI
export, masked mean pooling, L2 normalization, CLS and SEP, and the prompts
`query: ` and `passage: `. Its tokenizer matches BGE by hash. Both E5 limits
processed 1,434 tokens each split with a maximum of nine and identical
rankings. Longer native-context benefits remain unmeasured.

Nomic uses nomic-ai/nomic-embed-text-v1.5 INT8 with masked mean pooling,
layer normalization across all 768 dimensions and L2 normalization.
The prompts are `search_query: ` and `search_document: `. It uses the same
tokenizer hash as BGE and E5, including CLS and SEP. Each split processed
1,762 tokens including queries and the delta build. The longest input
had 11 tokens. The shared 256-token cap and unscaled 2,048-token limit
gave identical rankings. No rotary scaling or dimension reduction was used.
The local ONNX bytes are pinned by hash. No upstream revision was inferred.

Place x-model_quantized.onnx in the bge directory and
onnx-model_qint8_avx512_vnni.onnx in e5 and onnx-model_int8.onnx in
nomic, each with tokenizer.json.
Set encoders to their parent directory. The alias run is optional and exploratory.

    for name in bge e5 nomic; do
        native=512
        if [ "$name" = nomic ]; then native=2048; fi
        for limit in 256 "$native"; do
            python3 -IB scripts/retrieval_long_encoders.py "$split" "$encoders/$name" "$name" "$limit" > "$out/$split-$name$limit-tree.json"
        done
    done
    python3 -IB scripts/retrieval_long.py "$split" - alias > "$out/$split-fts-alias.json"
    python3 -IB scripts/retrieval_long_score.py "$out" "$split" tree

To reproduce only the follow-up with the two Nomic runs and full Porter
in the output directory, use the following commands.

    NOMIC_DIR="$encoders/nomic" MINILM_DIR="$models" python3 -IB scripts/retrieval_long_test.py
    python3 -IB scripts/retrieval_long_score.py "$out" "$split" tree nomic

## Measurements

C20, R5, packed and first count successes out of 48 at each cutoff.
Packed and correctly cited counts coincide. MRR uses zero outside 20.
Err and missed count unsupported citations and missed escalations.
Losses are paired packed misses against full Porter grouped by 50, 250,
1000 and 8000 tokens, then beginning, middle and end. Gains are paired
wins. Bytes sum packets across 60 requests. Skips count fifth rows or
over-budget entries. Units and fallback count native and overflow postings.
Index bytes combine SQLite serialization, raw vectors and compact span
maps, excluding original records, runtime structures and model weights.
Setup uses CPU seconds including loading. Update is CPU milliseconds to
build an isolated eight-parent delta on the loaded encoder, excluding
merge and persistence. Query CPU is a mean. Wall percentiles use nearest
rank. Peak memory covers the worker including delta construction.

### dev

    arm C20 R5 packed first MRR err missed losses(size/pos) gains bytes skips units fallback index setup_s update_ms peak_KiB cpu_ms p50_ms p95_ms
    fts-prefix 34 22 19 9 0.322 0 0 6,6,3,0/2,6,7 6 18952 60 96 0 51745 0.002 0.865 25788 0.835 0.772 1.445
    fts-full 34 31 28 19 0.476 0 0 0,0,0,0/0,0,0 0 19113 60 96 0 1305217 0.023 2.554 28820 0.303 0.27 0.514
    fts-fields 47 29 23 5 0.32 0 0 6,7,2,0/6,4,5 10 18582 60 192 0 1307809 0.023 2.303 27792 0.922 0.894 1.314
    fts-windows 46 30 26 10 0.355 0 0 0,5,3,0/1,2,5 6 18913 60 1584 0 2143865 0.105 8.664 33396 0.948 0.691 2.41
    fts-claims 24 10 8 2 0.129 0 0 10,9,3,0/8,7,7 2 11454 36 96 0 27409 0.014 1.5 27200 0.556 0.694 1.125
    fts-context 45 23 21 12 0.392 0 0 0,9,4,0/6,5,2 6 19177 60 1584 0 2143961 0.128 8.641 32892 1.893 1.917 2.855
    fts-tree 24 24 24 24 0.5 0 0 6,5,0,0/4,5,2 7 9585 24 96 0 27409 0.014 1.629 27064 0.412 0.114 1.147
    fts-multi 48 30 24 6 0.34 0 0 6,6,2,0/5,4,5 10 18450 60 192 0 38097 0.021 2.099 27408 0.875 0.922 1.327
    dense-prefix 48 23 21 12 0.39 0 0 5,8,3,0/1,7,8 9 18870 60 96 0 150049 1.726 114.336 126624 4.048 3.865 6.281
    dense-full 40 24 20 9 0.333 0 0 2,11,0,0/4,5,4 5 19036 60 48 48 1329793 4.953 375.821 236636 3.464 3.374 4.349
    dense-fields 48 27 24 7 0.363 0 0 1,8,2,0/6,2,3 7 19038 60 1296 0 2031697 103.983 12593.162 239092 6.401 5.725 10.49
    dense-windows 40 22 21 9 0.312 0 0 0,8,3,0/1,5,5 4 18882 60 1584 0 2483833 198.4 10559.978 207500 4.574 4.581 5.64
    dense-claims 45 19 16 2 0.212 0 0 7,6,4,0/5,7,5 5 19249 60 96 0 150289 0.654 22.823 115968 4.024 4.068 4.706
    dense-context 47 30 27 10 0.39 0 0 2,7,1,0/1,5,4 9 19215 60 1584 0 2483929 182.193 20002.827 210376 6.924 5.961 12.467
    dense-tree 48 48 48 40 0.911 0 0 0,0,0,0/0,0,0 20 19059 60 96 0 150289 0.839 29.664 115720 5.988 5.166 10.285
    dense-multi 48 32 27 8 0.377 0 0 3,8,3,0/4,4,6 13 19207 60 192 0 300241 1.082 54.629 113600 6.559 5.619 10.279
    bge256-tree 48 48 48 37 0.882 0 0 0,0,0,0/0,0,0 20 19117 60 96 0 150289 0.96 41.701 132332 11.994 10.451 21.502
    bge512-tree 48 48 48 37 0.882 0 0 0,0,0,0/0,0,0 20 19117 60 96 0 150289 0.742 25.016 132096 15.653 16.842 21.861
    e5256-tree 48 48 48 37 0.878 0 0 0,0,0,0/0,0,0 20 18999 60 96 0 150289 1.17 69.095 139128 11.224 12.23 15.591
    e5512-tree 48 48 48 37 0.878 0 0 0,0,0,0/0,0,0 20 18999 60 96 0 150289 0.992 31.607 140812 8.251 7.732 12.739
    nomic256-tree 48 48 48 39 0.903 0 0 0,0,0,0/0,0,0 20 19133 60 96 0 297745 1.763 109.475 320824 16.513 16.143 18.988
    nomic2048-tree 48 48 48 39 0.903 0 0 0,0,0,0/0,0,0 20 19133 60 96 0 297745 1.699 95.617 321436 17.014 16.485 19.246
    fts-alias 48 48 48 48 1.0 0 0 0,0,0,0/0,0,0 20 17119 48 96 0 27409 0.016 1.911 27452 0.965 0.972 1.541
    Selected dense-tree

### held

    arm C20 R5 packed first MRR err missed losses(size/pos) gains bytes skips units fallback index setup_s update_ms peak_KiB cpu_ms p50_ms p95_ms
    fts-prefix 41 24 19 11 0.347 0 0 5,8,3,0/1,6,9 5 19314 60 96 0 51841 0.003 1.031 26088 1.289 1.278 1.996
    fts-full 36 34 30 22 0.537 0 0 0,0,0,0/0,0,0 0 19533 60 96 0 1305313 0.033 3.293 27964 0.456 0.449 0.587
    fts-fields 48 30 24 6 0.34 0 0 6,6,3,0/6,4,5 9 19005 60 192 0 1308001 0.033 3.356 26352 1.459 1.488 2.191
    fts-windows 47 33 27 10 0.376 0 0 0,5,3,0/1,2,5 5 19337 60 1584 0 2145449 0.168 14.546 31916 0.815 0.519 1.809
    fts-claims 24 10 8 2 0.129 0 0 10,10,4,0/9,7,8 2 11844 36 96 0 27505 0.022 2.671 25440 0.972 1.237 1.978
    fts-context 48 26 23 12 0.413 0 0 0,10,5,0/7,5,3 8 19754 60 1584 0 2145545 0.148 13.158 32148 2.137 2.213 2.984
    fts-tree 24 24 24 24 0.5 0 0 6,6,0,0/4,5,3 6 9852 24 96 0 27505 0.025 2.785 25512 0.715 0.33 1.777
    fts-multi 48 30 24 6 0.34 0 0 6,6,3,0/6,4,5 9 19005 60 192 0 38289 0.022 2.499 25840 1.522 1.714 2.573
    dense-prefix 46 27 23 14 0.427 0 0 5,6,3,0/0,6,8 7 19328 60 96 0 150145 3.986 309.6 126660 9.272 9.273 12.062
    dense-full 40 24 23 7 0.319 0 0 1,12,0,0/4,5,4 6 19577 60 48 48 1329889 10.363 1099.092 236588 6.545 7.797 9.434
    dense-fields 48 28 24 5 0.335 0 0 5,7,6,0/7,5,6 12 19604 60 1296 0 2032993 185.679 10821.382 228708 6.924 6.449 8.844
    dense-windows 44 20 17 7 0.279 0 0 1,11,4,0/4,6,6 3 19261 60 1584 0 2485417 206.211 11227.966 205860 4.876 4.766 6.184
    dense-claims 41 12 10 1 0.157 0 0 12,9,4,0/10,7,8 5 19738 60 96 0 150385 1.407 45.164 114404 8.731 8.964 13.618
    dense-context 46 35 30 7 0.371 0 0 0,5,4,0/4,3,2 9 19655 60 1584 0 2485513 206.827 11476.341 207192 5.473 5.428 6.877
    dense-tree 48 48 48 35 0.851 0 0 0,0,0,0/0,0,0 18 19617 60 96 0 150385 1.41 57.137 113600 9.844 9.81 13.485
    dense-multi 48 27 23 8 0.354 0 0 6,9,4,0/11,4,4 12 19795 60 192 0 300433 1.875 101.868 114544 6.833 6.375 13.71
    bge256-tree 48 48 48 38 0.884 0 0 0,0,0,0/0,0,0 18 19592 60 96 0 150385 0.727 23.259 133088 9.354 8.819 16.408
    bge512-tree 48 48 48 38 0.884 0 0 0,0,0,0/0,0,0 18 19592 60 96 0 150385 0.711 25.738 132572 10.707 9.537 19.768
    e5256-tree 48 48 48 41 0.927 0 0 0,0,0,0/0,0,0 18 19607 60 96 0 150385 0.936 34.545 137532 8.323 7.948 12.605
    e5512-tree 48 48 48 41 0.927 0 0 0,0,0,0/0,0,0 18 19607 60 96 0 150385 1.059 38.92 139476 8.589 7.951 13.478
    nomic256-tree 48 48 47 44 0.949 0 0 0,0,0,0/0,0,0 17 19659 60 96 0 297841 1.777 98.161 320724 18.35 17.771 23.898
    nomic2048-tree 48 48 47 44 0.949 0 0 0,0,0,0/0,0,0 17 19659 60 96 0 297841 1.699 91.45 321196 17.223 16.825 21.112
    fts-alias 48 48 48 48 1.0 0 0 0,0,0,0/0,0,0 18 17598 48 96 0 27505 0.018 2.089 27284 0.919 0.917 1.455
