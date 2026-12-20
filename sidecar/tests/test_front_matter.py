import json
from pathlib import Path

from cockpit.vault.courses import parse_front_matter, read_front_matter


def test_quoted_title_round_trips():
    title = 'He said "hi" \\ and left: ąę'
    fields = parse_front_matter(f"---\ntitle: {json.dumps(title, ensure_ascii=False)}\n---\n")
    assert fields["title"] == title


def test_plain_and_single_quoted_values_still_parse():
    fields = parse_front_matter("---\na: plain\nb: 'single'\nc: [x, \"y\"]\n---\n")
    assert fields == {"a": "plain", "b": "single", "c": ["x", "y"]}


def test_read_front_matter_reads_past_one_kilobyte(tmp_path: Path):
    path = tmp_path / "doc.md"
    path.write_text(f"---\nnote: {'x' * 3000}\ndoc_id: abc\n---\n\nbody\n", encoding="utf-8")
    assert read_front_matter(path)["doc_id"] == "abc"


def test_read_front_matter_ignores_files_without_front_matter(tmp_path: Path):
    path = tmp_path / "plain.md"
    path.write_text("no header\n---\ndoc_id: nope\n", encoding="utf-8")
    assert read_front_matter(path) == {}
