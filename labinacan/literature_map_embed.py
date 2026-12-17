"""The literature map's embeddings, each kept on disk so that it is computed once (#11).

Most runs of :mod:`labinacan.literature_map` add or change one review. The other texts are
the same as last time, so their embeddings come from a file in the project's cache folder.
With every text in the file, PyTorch and the model are not loaded at all.

The model runs on the CPU, also where there is a GPU. A GPU's embeddings differ in the last
digits, and UMAP can turn that into another map.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from labinacan.config import config
from labinacan.site.disk_memo import DiskMemo

MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def cache_dir() -> Path:
    """The folder of the embeddings: ``~/.cache/<command>``, as for the site's Tailwind.

    The map also runs with no ``[tool.labinacan]`` table, and then the name is ``labinacan``.
    """
    try:
        name = config().command
    except LookupError:
        name = "labinacan"
    return Path.home() / ".cache" / name


def load_model():
    """The model, from the local Hugging Face cache, or from the Hub when it isn't there.

    Looking in the cache first saves the requests that check the Hub for a new version.
    """
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(MODEL, device="cpu", local_files_only=True)
    except OSError:  # not downloaded yet
        return SentenceTransformer(MODEL, device="cpu")


def embed(texts: list[str]):
    """The normalised embedding of each text, computed only for a text that is not on disk.

    Args:
        texts: The texts.

    Returns:
        One row per text, in order.
    """
    import numpy as np

    memo = DiskMemo("literature-embeddings", MODEL.encode(), cache_dir)
    keys = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
    rows = {key: memo.get(key) for key in keys}
    new = {key: text for key, text in zip(keys, texts, strict=True) if rows[key] is None}
    if new:
        made = load_model().encode(list(new.values()), normalize_embeddings=True)
        for key, row in zip(new, np.asarray(made, dtype=np.float32).tolist(), strict=True):
            rows[key] = row
            memo.put(key, row)
        memo.save()
    return np.array([rows[key] for key in keys], dtype=np.float32)
