import random
import string

from hypothesis import assume, given
from hypothesis import strategies as st

from chunk_fixtures import make_chunk
from cockpit.citations.models import Marker, Reason
from cockpit.citations.verifier import check_marker
from cockpit.index.models import Chunk

CHUNKS = {"c1": make_chunk()}
WORDS = st.text(alphabet=string.ascii_lowercase, min_size=4, max_size=9)


def reason(quote: str, chunk_id: str = "c1", allowed=None):
    return check_marker(Marker(chunk_id=chunk_id, quote=quote), CHUNKS, allowed).reason


def test_exact_quote_passes():
    assert reason("flows from hot bodies") is None


def test_unknown_chunk_and_scope():
    assert reason("flows from hot bodies", "zz") is Reason.unknown_chunk
    assert reason("flows from hot bodies", allowed={"c2"}) is Reason.out_of_scope
    assert reason("flows from hot bodies", allowed={"c1"}) is None


def test_short_and_missing_quotes_fail():
    assert reason("hot bodies") is Reason.too_short
    assert reason("flows from cold bodies") is Reason.not_found


def test_quote_across_line_break_hyphen_verifies():
    chunk = Chunk(
        chunk_id="h",
        doc_id="d",
        course="c",
        text="the infor-\nmation is stored",
        embed_text="",
        heading_path=[],
        spans=[],
    )
    marker = Marker(chunk_id="h", quote="the information is stored")
    assert check_marker(marker, {"h": chunk}).ok


def noisy(quote: str, seed: int) -> str:
    rng = random.Random(seed)
    parts = []
    for word in quote.split(" "):
        if len(word) > 3 and rng.random() < 0.4:
            cut = rng.randrange(1, len(word) - 1)
            word = word[:cut] + rng.choice(["-\n", "\u00ad", "-\n  "]) + word[cut:]
        parts.append(word.replace("fi", "\ufb01"))
    return "".join(part + rng.choice([" ", "  ", "\n", " \t "]) for part in parts).strip()


@given(
    st.lists(WORDS, min_size=6, max_size=14), st.integers(0, 5), st.integers(3, 6), st.integers()
)
def test_noisy_substring_of_three_or_more_words_verifies(words, start, length, seed):
    chunk = Chunk(
        chunk_id="x",
        doc_id="d",
        course="c",
        text=" ".join(words),
        embed_text="",
        heading_path=[],
        spans=[],
    )
    picked = words[start : start + length]
    assume(len(picked) >= 3)
    quote = " ".join(picked)
    assert check_marker(Marker(chunk_id="x", quote=noisy(quote, seed)), {"x": chunk}).ok


@given(st.lists(WORDS, min_size=6, max_size=14, unique=True), st.integers(0, 2), st.integers())
def test_one_changed_word_never_verifies(words, start, seed):
    chunk = Chunk(
        chunk_id="x",
        doc_id="d",
        course="c",
        text=" ".join(words),
        embed_text="",
        heading_path=[],
        spans=[],
    )
    picked = words[start : start + 4]
    picked[seed % 4] = picked[seed % 4] + "q"
    assert not check_marker(Marker(chunk_id="x", quote=" ".join(picked)), {"x": chunk}).ok
