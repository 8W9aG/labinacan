"""The social state in R2, and a missing state (8W9aG/openinterpretability#8871)."""

import json

import pytest
from botocore.exceptions import ClientError
from click.testing import CliRunner

from labinacan import cli as lab
from labinacan.social import remote
from labinacan.social.feed import Entry
from labinacan.social.run import MissingState, State, load_state, run, save_state
from labinacan.sync import r2
from labinacan.sync.r2 import plan_sync

PAPER = Entry("https://x.org/research/p/index.html", "A paper", "https://x.org/research/p/", "S.")
NEW = Entry("https://x.org/research/q/index.html", "New", "https://x.org/research/q/", "T.")
FEED = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">{}</feed>"""
ENTRY = "<entry><id>{0}</id><title>{1}</title><link href='{0}'/><summary>S.</summary></entry>"
KEYS = {k: "k" for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")}
R2_ENV = {"CF_ACCOUNT_ID": "a", "R2_ACCESS_KEY_ID": "b", "R2_SECRET_ACCESS_KEY": "c"}


class Body:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


class Bucket:
    """A bucket that holds objects by key and records each put."""

    def __init__(self, objects=None, error="NoSuchKey"):
        self.objects, self.puts, self.error = dict(objects or {}), [], error

    def get_object(self, Bucket, Key):  # noqa: N803 (boto3's names)
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": self.error}}, "GetObject")
        return {"Body": Body(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, ContentType, CacheControl):  # noqa: N803
        self.objects[Key] = Body
        self.puts.append((Bucket, Key, ContentType, CacheControl))


def test_a_missing_state_raises_and_posts_nothing(tmp_path):
    sent = []
    with pytest.raises(MissingState, match="seed one to start"):
        run(tmp_path / "x.json", {"papers": [PAPER]}, lambda t, m: sent.append(t), now=0)
    assert sent == [] and not (tmp_path / "x.json").exists()


def test_a_seed_records_every_entry_and_then_posts_the_reposts(tmp_path):
    path, sent = tmp_path / "x.json", []
    lines = run(path, {"papers": [PAPER, NEW]}, lambda t, m: sent.append(t) or "9", now=5,
                repost=frozenset({NEW.id}), seed=True)  # fmt: skip
    assert lines == ["seeded 2 entries; posted nothing", "posted 9: New"]
    assert len(sent) == 1 and load_state(path).posted == {PAPER.id, NEW.id}


def test_a_dry_run_seed_writes_no_state(tmp_path):
    lines = run(tmp_path / "x.json", {"papers": [PAPER]}, None, now=0, seed=True)
    assert lines == ["seeded 1 entries; posted nothing", "nothing new"]
    assert not (tmp_path / "x.json").exists()


def test_a_seed_leaves_a_state_that_exists_alone(tmp_path):
    path, sent = tmp_path / "x.json", []
    save_state(path, State({PAPER.id}, [], {"papers"}))
    lines = run(path, {"papers": [NEW, PAPER]}, lambda t, m: sent.append(t) or "9", now=0,
                seed=True)  # fmt: skip
    assert lines == ["posted 9: New"]


def test_fetch_downloads_the_state_and_makes_its_folder(tmp_path):
    bucket = Bucket({remote.STATE_KEY: b'{"posted": []}'})
    path = tmp_path / "a" / "x.json"
    assert remote.fetch_state(bucket, "b", path) is True
    assert path.read_bytes() == b'{"posted": []}'


@pytest.mark.parametrize("code", ["NoSuchKey", "404"])
def test_fetch_of_a_missing_state_changes_nothing(tmp_path, code):
    path = tmp_path / "x.json"
    assert remote.fetch_state(Bucket(error=code), "b", path) is False
    assert not path.exists()


def test_fetch_raises_any_other_error(tmp_path):
    with pytest.raises(ClientError):
        remote.fetch_state(Bucket(error="AccessDenied"), "b", tmp_path / "x.json")


def test_push_uploads_the_state_uncached(tmp_path):
    path, bucket = tmp_path / "x.json", Bucket()
    path.write_text("{}")
    remote.push_state(bucket, "b", path)
    assert bucket.objects == {".social/x.json": b"{}"}
    assert bucket.puts == [("b", ".social/x.json", "application/json", "no-store")]


def test_a_sync_with_delete_keeps_the_social_state(tmp_path):
    plan = plan_sync({}, {".social/x.json": "0", "p/.social/x.json": "0", "old.html": "0"},
                     delete=True, prefix="p/")  # fmt: skip
    assert plan.deletes == ["old.html"]
    plan = plan_sync({}, {".social/x.json": "0", "old.html": "0"}, delete=True)
    assert plan.deletes == ["old.html"]


@pytest.fixture
def feeds(tmp_path):
    papers = tmp_path / "papers.xml"
    papers.write_text(FEED.format(ENTRY.format(PAPER.id, PAPER.title)
                                  + ENTRY.format(NEW.id, NEW.title)))  # fmt: skip
    return papers


@pytest.fixture
def bucket(monkeypatch):
    found = Bucket()
    monkeypatch.setattr(r2, "make_client", lambda config: found)
    return found


@pytest.fixture
def posts(monkeypatch):
    from labinacan.social import poster

    sent = []

    class Poster:
        def __init__(self, keys):
            pass

        def post(self, text, media=None, reply_to=None):
            if "fail" in sent:
                raise OSError("HTTP Error 503")
            sent.append(text)
            return str(len(sent))

    monkeypatch.setattr(poster, "XPoster", Poster)
    return sent


def _post(tmp_path, feeds, *args):
    state = tmp_path / "state" / "x.json"
    argv = ["post", "--papers", str(feeds), "--posts", str(tmp_path / "none.xml"),
            "--state", str(state), "--bucket", "b", *args]  # fmt: skip
    return CliRunner().invoke(lab.social_group, argv, env={**KEYS, **R2_ENV}), state


def test_the_cli_fails_on_a_missing_state_in_the_bucket(tmp_path, feeds, bucket, posts):
    state = tmp_path / "state" / "x.json"
    save_state(state, State({PAPER.id}))  # a stale local file doesn't count
    out, _ = _post(tmp_path, feeds)
    assert out.exit_code == 1 and "No state in b/.social/x.json" in out.output
    assert "run again with --seed" in out.output
    assert posts == [] and bucket.puts == [] and not state.exists()


def test_the_cli_seeds_the_bucket_with_seed(tmp_path, feeds, bucket, posts):
    out, _ = _post(tmp_path, feeds, "--seed")
    assert out.exit_code == 0, out.output
    assert posts == [] and "seeded 2 entries" in out.output
    assert set(json.loads(bucket.objects[".social/x.json"])["posted"]) == {PAPER.id, NEW.id}


def test_the_cli_posts_what_the_bucket_lacks_and_uploads_it(tmp_path, feeds, bucket, posts):
    bucket.objects[".social/x.json"] = json.dumps({"posted": [PAPER.id]}).encode()
    out, _ = _post(tmp_path, feeds)
    assert out.exit_code == 0, out.output
    assert "Fetched the state from b/.social/x.json" in out.output and len(posts) == 1
    assert set(json.loads(bucket.objects[".social/x.json"])["posted"]) == {PAPER.id, NEW.id}


def test_the_cli_uploads_the_state_after_a_failed_post(tmp_path, feeds, bucket, posts):
    bucket.objects[".social/x.json"] = json.dumps({"posted": []}).encode()
    posts.append("fail")
    out, _ = _post(tmp_path, feeds)
    assert out.exit_code == 1 and "posting failed" in out.output
    assert bucket.puts == [("b", ".social/x.json", "application/json", "no-store")]


def test_a_dry_run_uploads_nothing(tmp_path, feeds, bucket, posts):
    bucket.objects[".social/x.json"] = json.dumps({"posted": [PAPER.id]}).encode()
    out, _ = _post(tmp_path, feeds, "--dry-run")
    assert out.exit_code == 0 and "would post" in out.output and bucket.puts == []
