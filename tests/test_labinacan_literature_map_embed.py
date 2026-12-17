"""The literature map embeds each text once and keeps it on disk (#11)."""

import sys
import types
from pathlib import Path

import pytest

from labinacan import literature_map_embed as lme
from labinacan.config import config

np = pytest.importorskip("numpy")  # in the map extra; the base package needs none


class _Model:
    """A model whose embedding of a text is its length and a third, which floats round."""

    def __init__(self):
        self.calls = []

    def encode(self, texts, normalize_embeddings):
        assert normalize_embeddings
        self.calls.append(texts)
        return np.array([[len(t), 1 / 3] for t in texts], dtype=np.float32)


@pytest.fixture
def model(monkeypatch, tmp_path):
    made = _Model()
    monkeypatch.setattr(lme, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(lme, "load_model", lambda: made)
    return made


def test_only_a_new_text_is_embedded_and_the_rest_come_back_exactly(model):
    first = lme.embed(["a", "bb", "a"])
    assert model.calls == [["a", "bb"]]  # a repeated text once
    second = lme.embed(["ccc", "bb", "a"])
    assert model.calls[1:] == [["ccc"]]
    assert second.dtype == np.float32 and second[:, 0].tolist() == [3, 2, 1]
    assert np.array_equal(second[1:], first[[1, 0]])


def test_the_model_is_not_loaded_when_every_text_is_on_disk(model, monkeypatch):
    lme.embed(["a"])
    monkeypatch.setattr(lme, "load_model", lambda: pytest.fail("loaded the model"))
    assert lme.embed(["a"]).tolist() == [[1, np.float32(1 / 3)]]


def test_another_model_has_its_own_embeddings(model, monkeypatch):
    lme.embed(["a"])
    monkeypatch.setattr(lme, "MODEL", "another/model")
    lme.embed(["a"])
    assert model.calls == [["a"], ["a"]]


@pytest.mark.parametrize("downloaded", [True, False])
def test_the_hub_is_asked_only_when_the_model_is_not_on_disk(monkeypatch, downloaded):
    calls = []

    def load(name, device, local_files_only=False):
        calls.append((name, device, local_files_only))
        if local_files_only and not downloaded:
            raise OSError("not in the cache")
        return "model"

    library = types.SimpleNamespace(SentenceTransformer=load)
    monkeypatch.setitem(sys.modules, "sentence_transformers", library)
    assert lme.load_model() == "model"
    assert calls == [(lme.MODEL, "cpu", True), (lme.MODEL, "cpu", False)][: 1 if downloaded else 2]


def test_the_cache_is_in_the_projects_folder_or_labinacans(monkeypatch):
    assert lme.cache_dir() == Path.home() / ".cache" / config().command

    def no_table():
        raise LookupError

    monkeypatch.setattr(lme, "config", no_table)
    assert lme.cache_dir() == Path.home() / ".cache" / "labinacan"
