import os
import re
import unicodedata
from pathlib import Path, PureWindowsPath

FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{n}" for n in range(1, 10)}
RESERVED |= {f"LPT{n}" for n in range(1, 10)}
POLISH = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "đ": "d"})


def is_reserved(name: str) -> bool:
    return name.split(".", 1)[0].rstrip(" ").upper() in RESERVED


def safe_name(name: str) -> str:
    if not name or FORBIDDEN.search(name):
        raise ValueError("Name has forbidden characters")
    if name.endswith((".", " ")) or name != name.lstrip():
        raise ValueError("Name has leading or trailing dots or spaces")
    if is_reserved(name):
        raise ValueError("Name is reserved")
    return name


def slugify(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.translate(POLISH))
    ascii_text = "".join(ch for ch in folded if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:80].strip("-")
    if not slug:
        raise ValueError("Text has no usable characters")
    return f"{slug}-x" if is_reserved(slug) else slug


def safe_join(root: Path, rel: str) -> Path:
    windows = PureWindowsPath(rel)
    if Path(rel).is_absolute() or windows.drive or windows.root or rel.startswith(("\\\\", "//")):
        raise ValueError("Path must be relative")
    base = root.resolve()
    target = (base / rel).resolve()
    inside = os.path.normcase(str(base))
    candidate = os.path.normcase(str(target))
    if os.path.commonpath([inside, candidate]) != inside:
        raise ValueError("Path leaves the root")
    return target
