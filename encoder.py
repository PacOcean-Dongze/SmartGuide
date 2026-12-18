from functools import lru_cache

import numpy as np
from db import HOME


@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 4
    tok = Tokenizer.from_file(str(HOME / "model/tokenizer.json"))
    return (tok.compile() if hasattr(tok, "compile") else tok), ort.InferenceSession(
        str(HOME / "model/bge.onnx"), opt, providers=["CPUExecutionProvider"]
    )


def encode(strings):
    tok, net = model()
    out = []
    for i in range(0, len(strings), 10):
        ids = [
            list(t.ids)[:159] + [102] if len(t.ids) > 160 else list(t.ids)
            for t in tok.encode_batch(strings[i : i + 10])
        ]
        arr = np.array([x + [0] * (max(map(len, ids)) - len(x)) for x in ids], np.int64)
        x = net.run(
            None,
            dict(
                input_ids=arr,
                attention_mask=(arr != 0).astype(np.int64),
                token_type_ids=arr * 0,
            ),
        )[0][:, 0]
        out.extend(x / np.linalg.norm(x, axis=1, keepdims=True))
    return np.array(out, dtype=np.float32)
