from pathlib import Path

import pytest

from cockpit.vault.courses import create_course, list_courses


def test_lists_courses_with_and_without_front_matter(tmp_path: Path) -> None:
    root = tmp_path / "Courses"
    (root / "Analiza").mkdir(parents=True)
    (root / "Analiza" / "course.md").write_text(
        '---\ntitle: "Analiza"\ncode: MAT1\ncalendar_tag: am\nrepos:\n  - a/b\n  - c/d\n---\n',
        encoding="utf-8",
    )
    (root / "Fizyka").mkdir()
    courses = list_courses(tmp_path, "Courses")
    assert [course.name for course in courses] == ["Analiza", "Fizyka"]
    assert courses[0].title == "Analiza"
    assert (courses[0].code, courses[0].calendar_tag, courses[0].repos) == (
        "MAT1",
        "am",
        ["a/b", "c/d"],
    )
    assert courses[1].title == "Fizyka"


def test_create_course_makes_subfolders(tmp_path: Path) -> None:
    course = create_course(tmp_path, "Courses", "Źródła łączności")
    folder = tmp_path / "Courses" / "Źródła łączności"
    assert {entry.name for entry in folder.iterdir()} == {
        "Sources",
        "Chats",
        "Flashcards",
        "course.md",
    }
    assert course.title == "Źródła łączności"
    assert [item.name for item in list_courses(tmp_path, "Courses")] == ["Źródła łączności"]


@pytest.mark.parametrize("name", ["../evil", "a/b", "con", ""])
def test_create_course_rejects_bad_names(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError):
        create_course(tmp_path, "Courses", name)
    assert not (tmp_path / "evil").exists()
