"""Optional BGE-small, E5-small and Nomic workers for the Stage A development winner."""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_long import eligible, frozen, run

BGE_MODEL = "6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4"
E5_MODEL = "ac5f66639a9975db4cbf37f0bc9322eb1459920cc3c8f854caef822a9a652997"
NOMIC_MODEL = "b4342336debaea79de872370664b0aaeb67dea4605513d00ee236ea871a81f27"
TOKENIZER = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"
INSTRUCTION = "Represent this sentence for searching relevant passages: "
NATIVE_LIMIT = {"bge": 512, "e5": 512, "nomic": 2048}
MODELS = {
    "bge": ("x-model_quantized.onnx", BGE_MODEL, INSTRUCTION, ""),
    "e5": ("onnx-model_qint8_avx512_vnni.onnx", E5_MODEL, "query: ", "passage: "),
    "nomic": ("onnx-model_int8.onnx", NOMIC_MODEL, "search_query: ", "search_document: "),
}


class Encoder:
    def __init__(self, folder, limit, name):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        self.limit = limit
        if name not in MODELS or limit not in (256, NATIVE_LIMIT[name]):
            raise ValueError("unsupported encoder or limit")
        self.name = name
        filename, digest, self.query_prompt, self.doc_prompt = MODELS[name]
        weights = folder/filename
        tokenizer = folder/"tokenizer.json"
        for path, expected in ((weights, digest), (tokenizer, TOKENIZER)):
            if sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(path.name)
        self.tokenizer = Tokenizer.from_file(str(tokenizer))
        self.tokenizer.no_truncation()
        self.tokenizer.enable_padding(length=None)
        ort.disable_telemetry_events()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(weights), opts, providers=["CPUExecutionProvider"])
        self.counts = []

    def query(self, texts):
        return self.embed(texts, self.query_prompt)

    def __call__(self, texts):
        return self.embed(texts, self.doc_prompt)

    def embed(self, texts, prompt):
        texts = [prompt+t for t in texts]
        np = self.np
        batches = []
        for i in range(0, len(texts), 8):
            batch = self.tokenizer.encode_batch(texts[i:i+8])
            if max(len(t.ids) for t in batch) > self.limit:
                raise ValueError("encoder input overflow")
            self.counts.extend(sum(t.attention_mask) for t in batch)
            inputs = {name: np.array([getattr(t, field) for t in batch], dtype=np.int64)
                      for name, field in (("input_ids", "ids"), ("attention_mask", "attention_mask"),
                                          ("token_type_ids", "type_ids"))}
            hidden = self.session.run(None, inputs)[0]
            pooled = hidden[:, 0]
            if self.name != "bge":
                mask = inputs["attention_mask"][:, :, None].astype(np.float32)
                pooled = (hidden*mask).sum(axis=1)/mask.sum(axis=1)
            if self.name == "nomic":
                # Full-width layer normalization before L2 normalization.
                centered = pooled - pooled.mean(axis=1, keepdims=True)
                pooled = centered / np.sqrt((centered**2).mean(axis=1, keepdims=True) + 1e-5)
            batches.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        matrix = np.concatenate(batches)
        if not np.isfinite(matrix).all():
            raise ValueError("invalid embedding")
        return matrix


if __name__ == "__main__":
    split, folder, name, limit = sys.argv[1:]
    arm = "tree"
    rows, queries, _ = frozen(split)
    models = []

    def load(path):
        models.append(Encoder(path, int(limit), name))
        return models[0]

    result = run(eligible(rows), queries, arm, folder, load)
    counts = models[0].counts
    print(json.dumps(dict(arm=arm, split=split, dense=True, encoder=name, limit=int(limit),
                          tokens=sum(counts), longest=max(counts), **result)))
