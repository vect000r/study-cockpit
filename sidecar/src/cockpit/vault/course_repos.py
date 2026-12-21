import os
import re
import tempfile
from pathlib import Path

from cockpit.vault.courses import FRONT_MATTER

REPOS_KEY = re.compile(r"repos:")
ITEM = re.compile(r"\s+-\s+")


def repos_block(repos: list[str]) -> list[str]:
    return ["repos:", *[f"  - {name}" for name in repos]] if repos else []


def replace_repos(front: list[str], repos: list[str]) -> list[str]:
    result: list[str] = []
    skipping = False
    placed = False
    for line in front:
        if REPOS_KEY.match(line):
            skipping = True
            if not placed:
                result.extend(repos_block(repos))
                placed = True
            continue
        if skipping and ITEM.match(line):
            continue
        skipping = False
        result.append(line)
    if not placed:
        result.extend(repos_block(repos))
    return result


def write_repos(manifest: Path, repos: list[str]) -> None:
    text = manifest.read_text(encoding="utf-8") if manifest.is_file() else ""
    match = FRONT_MATTER.match(text)
    if match is None:
        block = repos_block(repos)
        result = f"---\n{chr(10).join(block)}\n---\n{text}" if block else text
    else:
        updated = "\n".join(replace_repos(match.group(1).splitlines(), repos))
        result = text[: match.start(1)] + updated + text[match.end(1) :]
    handle, temp_name = tempfile.mkstemp(dir=manifest.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(result)
        os.replace(temp_name, manifest)
    except OSError:
        Path(temp_name).unlink(missing_ok=True)
        raise
