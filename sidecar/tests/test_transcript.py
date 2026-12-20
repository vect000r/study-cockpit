from datetime import date
from pathlib import Path

from cockpit.chat.models import ChatRecord
from cockpit.chat.state import ChatStore
from cockpit.chat.transcript import append_turn, chat_path, link_target, render_turn
from cockpit.citations.models import (
    AnswerResult,
    AnswerStatus,
    Citation,
    Dropped,
    Location,
    Reason,
    Segment,
)

GOLDEN = Path(__file__).parent / "golden" / "transcript_turn.md"


def answered() -> AnswerResult:
    citation = Citation(
        chunk_id="d:0",
        quote="energia nie\nginie",
        locations=[Location(page=3, bboxes=[]), Location(page=4, bboxes=[])],
    )
    return AnswerResult(
        status=AnswerStatus.answered,
        segments=[Segment(text="Energia jest zachowana.", citations=[citation])],
        dropped=[Dropped(text="Wymyślone zdanie.", reason=Reason.not_found)],
    )


def test_turn_matches_golden_file() -> None:
    turn = render_turn("Czym jest energia?", answered(), {"d:0": "Sources/Termodynamika"})
    assert turn == GOLDEN.read_text(encoding="utf-8")


def test_refused_turn_says_so() -> None:
    result = AnswerResult(status=AnswerStatus.refused, segments=[], dropped=[])
    assert "do not support an answer" in render_turn("Q?", result, {})


def test_link_targets() -> None:
    assert link_target("Courses/Fizyka/Sources/Termo.md") == "Sources/Termo"
    assert link_target("Courses/Fizyka/notatka.md") == "notatka"


def test_paths_for_course_and_everything(tmp_path: Path) -> None:
    day = date(2026, 12, 20)
    course = chat_path(tmp_path, "Courses", "Fizyka", day, "Czym jest entropia?")
    assert course == tmp_path / "Courses" / "Fizyka" / "Chats" / "2026-12-20-czym-jest-entropia.md"
    assert (
        chat_path(tmp_path, "Courses", None, day, "???")
        == tmp_path / "Chats" / "2026-12-20-chat.md"
    )


def test_append_never_rewrites_earlier_turns(tmp_path: Path) -> None:
    path = tmp_path / "Chats" / "c.md"
    append_turn(path, "abc", "first turn")
    before = path.read_bytes()
    append_turn(path, "abc", "second turn")
    after = path.read_bytes()
    assert after.startswith(before) and before.count(b"chat_id: abc") == 1
    assert after.count(b"chat_id") == 1 and b"\r" not in after


def test_chat_store_round_trip_and_corruption(tmp_path: Path) -> None:
    store = ChatStore(tmp_path)
    assert store.get("x") is None
    store.put("x", ChatRecord(session_id="s-1", transcript="a.md", course="Fizyka"))
    assert ChatStore(tmp_path).get("x").session_id == "s-1"
    (tmp_path / "chats.json").write_text("{broken", encoding="utf-8")
    assert store.get("x") is None
