"""Fetch a fixed pair of public model files and validate both before use."""

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

from db import HOME

FILES = [
    (
        "onnx/model_quantized.onnx",
        "bge.onnx",
        "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
    ),
    (
        "tokenizer.json",
        "tokenizer.json",
        "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    ),
]


def fetch():
    folder = HOME / "model"
    folder.mkdir(exist_ok=True)
    endpoint = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
    for remote, name, expected in FILES:
        target = folder / name
        if (
            target.exists()
            and hashlib.sha256(target.read_bytes()).hexdigest() == expected
        ):
            continue
        print("Downloading", name)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp) / name
            with (
                urlopen(
                    endpoint + "/Xenova/bge-small-zh-v1.5/resolve/main/" + remote,
                    timeout=120,
                ) as source,
                path.open("wb") as out,
            ):
                shutil.copyfileobj(source, out)
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError("Unexpected checksum: " + name)
            path.replace(target)
    print("Model ready")


if __name__ == "__main__":
    fetch()
