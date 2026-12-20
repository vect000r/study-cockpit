import json
import re
from pathlib import Path

from pydantic import BaseModel

from cockpit.vault.paths import safe_join, safe_name

SUBFOLDERS = ("Sources", "Chats", "Flashcards")
FRONT_MATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.DOTALL)


class Course(BaseModel):
    name: str
    title: str
    code: str | None = None
    calendar_tag: str | None = None
    repos: list[str] = []


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return str(json.loads(value))
        except ValueError:
            return value[1:-1]
    return value.strip("\"'")


def read_front_matter(path: Path) -> dict[str, str | list[str]]:
    lines: list[str] = []
    with path.open(encoding="utf-8", newline="") as stream:
        for line in stream:
            lines.append(line)
            if len(lines) > 1 and line.rstrip("\r\n") == "---":
                break
    return parse_front_matter("".join(lines))


def parse_front_matter(text: str) -> dict[str, str | list[str]]:
    match = FRONT_MATTER.match(text)
    fields: dict[str, str | list[str]] = {}
    key = None
    for line in match.group(1).splitlines() if match else []:
        item = re.match(r"\s*-\s+(.*)", line)
        if item and key and isinstance(fields.get(key), list):
            fields[key].append(unquote(item.group(1)))
            continue
        pair = re.match(r"([A-Za-z_]+):\s*(.*)", line)
        if not pair:
            continue
        key, value = pair.group(1), pair.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            fields[key] = [unquote(part) for part in value[1:-1].split(",") if part.strip()]
        elif value:
            fields[key] = unquote(value)
        else:
            fields[key] = []
    return fields


def read_course(folder: Path) -> Course:
    manifest = folder / "course.md"
    fields = parse_front_matter(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}

    def text(key: str) -> str | None:
        value = fields.get(key)
        return value if isinstance(value, str) and value else None

    repos = fields.get("repos")
    return Course(
        name=folder.name,
        title=text("title") or folder.name,
        code=text("code"),
        calendar_tag=text("calendar_tag"),
        repos=repos if isinstance(repos, list) else [],
    )


def list_courses(vault: Path, courses_dir: str) -> list[Course]:
    root = safe_join(vault, courses_dir)
    if not root.is_dir():
        return []
    return [read_course(entry) for entry in sorted(root.iterdir()) if entry.is_dir()]


def create_course(vault: Path, courses_dir: str, name: str) -> Course:
    folder = safe_join(safe_join(vault, courses_dir), safe_name(name))
    folder.mkdir(parents=True)
    for sub in SUBFOLDERS:
        (folder / sub).mkdir()
    (folder / "course.md").write_text(f"---\ntitle: {name}\n---\n", encoding="utf-8")
    return read_course(folder)
