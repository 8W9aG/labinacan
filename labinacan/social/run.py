"""Which entries to post, and the state that remembers them (issue #4463).

The state is a small JSON file. It holds the id of every entry that is posted or seen, the
time of each post, and the feeds it has seen. An entry is *new* when its id isn't in the
state; the clock never decides that. The first run, with no state, records every entry in
the feeds and posts nothing. So a new poster doesn't post fifty old entries at once. A feed
that is new to the state seeds the same way, so adding a feed posts nothing old (#5533).

- Each published paper and each site post gets its own post (#5533). Nothing else on the
  site posts.
- An entry with a thread (``thread.yaml``, #5833) posts it as one unit: each tweet replies
  to the one before. The state keeps the ids of the tweets posted so far, so a run after a
  failure goes on from the next tweet. It never posts a tweet twice, and the entry counts
  as posted only when its thread is whole.
- Every new entry posts on the run that finds it. This module sets no daily limit (#6081).
  X's own limits apply: a post that X refuses fails the run, and the deploy reports it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from labinacan.errors import LabinacanError
from labinacan.social.feed import Entry, Media
from labinacan.social.message import paper_post, site_post

# Each feed that posts, by name, and how its entries become posts. Papers go first.
MESSAGES: dict[str, Callable[[Entry], str]] = {"papers": paper_post, "posts": site_post}
# The feeds that a state saved before #5533 had seen: it has no "feeds" key.
LEGACY_FEEDS = frozenset({"papers"})


class MissingState(LabinacanError):
    """There is no state, and the run was not asked to seed one."""


@dataclass
class State:
    """The ids already posted or seen, the times of the posts made, and the feeds seen."""

    posted: set[str] = field(default_factory=set)
    times: list[float] = field(default_factory=list)
    feeds: set[str] = field(default_factory=lambda: set(LEGACY_FEEDS))
    threads: dict[str, list[str]] = field(default_factory=dict)  # a thread's tweets so far


def load_state(path: Path) -> State | None:
    """The state at ``path``, or None when there is none yet.

    A state saved before #5533 has no ``feeds`` key. It counts as having seen the papers
    feed only, so the posts feed seeds on its first run.

    Args:
        path: The state's JSON file.

    Returns:
        The state, or None when the file doesn't exist.

    Examples:
        >>> import tempfile
        >>> path = Path(tempfile.mkdtemp()) / "x.json"
        >>> load_state(path) is None
        True
        >>> save_state(path, State({"u2", "u1"}, [3.0], {"papers", "posts"}))
        >>> state = load_state(path)
        >>> sorted(state.posted), state.times, sorted(state.feeds)  # a set's order varies
        (['u1', 'u2'], [3.0], ['papers', 'posts'])
        >>> _ = path.write_text('{"posted": ["u1"], "times": []}')  # from before #5533
        >>> sorted(load_state(path).feeds)
        ['papers']
    """
    if not Path(path).exists():
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    feeds = set(data.get("feeds", LEGACY_FEEDS))
    posted, times = set(data.get("posted", [])), list(data.get("times", []))
    return State(posted, times, feeds, dict(data.get("threads", {})))


def save_state(path: Path, state: State) -> None:
    """Write ``state`` to ``path``.

    Args:
        path: The state's JSON file. Its folder is made if it is missing.
        state: The state to write.

    Examples:
        >>> import tempfile
        >>> path = Path(tempfile.mkdtemp()) / "a" / "x.json"
        >>> save_state(path, State({"u1"}, [1.0], {"papers"}))
        >>> print(path.read_text(), end="")
        {
         "feeds": [
          "papers"
         ],
         "posted": [
          "u1"
         ],
         "times": [
          1.0
         ]
        }
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    data = {"feeds": sorted(state.feeds), "posted": sorted(state.posted),
            "times": sorted(state.times)}  # fmt: skip
    if state.threads:  # only while a thread is unfinished
        data["threads"] = dict(sorted(state.threads.items()))
    Path(path).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def planned(state: State, feeds: dict[str, list[Entry]]) -> list[tuple[str, list[tuple]]]:
    r"""Each entry to post, papers first, then site posts: its id and its tweets.

    An entry with a thread gives each of its tweets (#5833). Any other gives one post, with
    its head figure.

    Args:
        state: What was posted or seen already.
        feeds: Each feed's entries, by name (a key of :data:`MESSAGES`).

    Returns:
        One ``(id, [(text, media), ...])`` per entry. ``media`` is a post's head figure or
        None, or a tweet's tuple of figures.

    Examples:
        >>> post = Entry("p1", "Hello", "https://x.org/p", "The first post.")
        >>> planned(State({"old"}), {"posts": [post]})
        [('p1', [('Hello\n\nThe first post.\nhttps://x.org/p', None)])]
    """
    out = []
    for name in MESSAGES:
        for e in feeds.get(name, []):
            if e.id not in state.posted:
                tweets = [(t.text, t.media) for t in e.thread] or [(MESSAGES[name](e), e.media)]
                out.append((e.id, tweets))
    return out


def preview(tweets: list[tuple]) -> str:
    r"""What a dry run prints for one entry: each tweet with its length and its media.

    Args:
        tweets: The entry's tweets, as :func:`planned` gives them.

    Returns:
        The text to print.

    Examples:
        >>> print(preview([("Hello https://x.org/p", None)]))
        would post (29 of 280):
        Hello https://x.org/p
    """
    from labinacan.social.message import LIMIT, length

    if len(tweets) == 1:
        text, media = tweets[0]
        shown = f"\n[{media.type}: {media.alt}]" if media is not None else ""
        return f"would post ({length(text)} of {LIMIT}):\n{text}{shown}"
    out = [f"would post a thread of {len(tweets)}:"]
    for n, (text, media) in enumerate(tweets, 1):
        out.append(f"--- {n}/{len(tweets)} ({length(text)} of {LIMIT})\n{text}")
        out += [f"[{m.type}: {m.alt}]" for m in media]
    return "\n".join(out)


def _post_entry(post: Callable, entry_id: str, tweets: list[tuple], state: State,
                state_path: Path, now: float, posted: list | None = None) -> list[str]:  # fmt: skip
    """Post an entry's tweets that are left, recording each one; return a line per tweet.

    A thread's tweets reply each to the one before, and the state keeps their ids after
    each one. So a failure loses nothing, and the next run goes on from the next tweet.

    Args:
        post: Posts a text with its media, and for a thread the id it replies to.
        entry_id: The entry's id.
        tweets: All the entry's tweets.
        state: The state, saved after each tweet.
        state_path: The state's JSON file.
        now: The time in seconds.
        posted: Gets ``(entry id, first post id)`` once the entry is whole (#5840).

    Returns:
        One ``posted <id>: <first line>`` line per tweet posted.
    """
    lines, done = [], state.threads.get(entry_id, [])
    for text, media in tweets[len(done) :]:
        if len(tweets) > 1:
            found = post(text, media, done[-1] if done else None)
            done.append(found)
            state.threads[entry_id] = done
        else:
            found = post(text, media)
        lines.append(f"posted {found}: {text.splitlines()[0]}")
        state.times.append(now)
        save_state(state_path, state)  # after each tweet, so a later failure loses nothing
    first = (done or [found])[0]  # a thread's head, or the one post
    state.posted.add(entry_id)
    state.threads.pop(entry_id, None)
    save_state(state_path, state)
    if posted is not None:
        posted.append((entry_id, first))
    return lines


def run(state_path: Path, feeds: dict[str, list[Entry]],
        post: Callable[[str, Media | None], str] | None,
        now: float, repost: frozenset[str] = frozenset(),
        posted: list | None = None, seed: bool = False) -> list[str]:  # fmt: skip
    """Post what is new and record it; return a line per action.

    With ``post`` None (a dry run), print the posts and change no state. ``repost`` names
    entries to post again although the state has them, for example the ones that a seed
    recorded as seen (#5527). The state keeps them as posted only after the post succeeds.

    Args:
        state_path: The state's JSON file.
        feeds: Each feed's entries, by name: ``papers`` and ``posts``.
        post: A function that posts a text with its media (or None) and returns the post's
            id, or None for a dry run.
        now: The time in seconds, which the state records for each post.
        repost: The ids of entries to post although the state has them.
        posted: Gets ``(entry id, first post id)`` for each entry posted whole (#5840).
        seed: With no state, record every entry as seen, then post only ``repost``.

    Returns:
        One line per action, such as ``posted <id>: <first line>``, or ``["nothing new"]``.

    Raises:
        MissingState: When there is no state and ``seed`` is False. Nothing is posted.

    Examples:
        >>> import tempfile
        >>> path = Path(tempfile.mkdtemp()) / "x.json"
        >>> paper = Entry("p1", "A bracket reader", "https://x.org/p", "It reads brackets.")
        >>> run(path, {"papers": [paper]}, lambda text, media: "42", now=0)  # doctest: +ELLIPSIS
        Traceback (most recent call last):
        ...
        labinacan.social.run.MissingState: no social state at ...; seed one to start
        >>> run(path, {"papers": [paper]}, lambda text, media: "42", now=0, seed=True)
        ['seeded 1 entries; posted nothing', 'nothing new']
        >>> new = Entry("s1", "Hello", "https://x.org/s", "The first post.")
        >>> run(path, {"papers": [paper], "posts": [new]}, lambda text, media: "43", now=10)
        ['seeded 1 entries of the new feed posts; posted nothing', 'nothing new']
        >>> newer = Entry("s2", "Again", "https://x.org/t", "The second post.")
        >>> run(path, {"papers": [paper], "posts": [newer, new]}, lambda text, media: "44", now=20)
        ['posted 44: Again']
    """
    entries = [e for found in feeds.values() for e in found]
    state, lines = load_state(state_path), []
    if state is None:
        if not seed:
            raise MissingState(f"no social state at {state_path}; seed one to start")
        state = State({e.id for e in entries}, [], set(feeds))
        if post is not None:
            save_state(state_path, state)
        lines.append(f"seeded {len(entries)} entries; posted nothing")
    for name in sorted(set(feeds) - state.feeds):  # a feed new to the state seeds (#5533)
        state.posted.update(e.id for e in feeds[name])
        state.feeds.add(name)
        if post is not None:
            save_state(state_path, state)
        lines.append(f"seeded {len(feeds[name])} entries of the new feed {name}; posted nothing")
    lines += [f"not in the feeds: {i}" for i in sorted(repost - {e.id for e in entries})]
    state.posted -= repost  # in memory only: the state saves an id again once it posts
    count = 0
    for entry_id, tweets in planned(state, feeds):
        left = tweets[len(state.threads.get(entry_id, [])) :]
        count += 1
        if post is None:
            lines.append(preview(left))
            continue
        lines += _post_entry(post, entry_id, tweets, state, state_path, now, posted)
    return lines if count else [*lines, "nothing new"]
