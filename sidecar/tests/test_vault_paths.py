import os
import sys
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cockpit.vault.paths import safe_join, safe_name, slugify

SEGMENTS = st.lists(
    st.text(alphabet=st.sampled_from(list("ab.:/\\ zł-_~")), max_size=6), max_size=5
)


@given(SEGMENTS)
def test_safe_join_never_leaves_root(parts: list[str]) -> None:
    root = Path(os.path.realpath(os.getcwd()))
    try:
        joined = safe_join(root, "/".join(parts))
    except ValueError:
        return
    assert joined == root or root in joined.parents


@pytest.mark.parametrize("rel", ["/etc/passwd", "../x", "a/../../x", "//host/share", "C:\\x"])
def test_safe_join_rejects_escapes(tmp_path: Path, rel: str) -> None:
    with pytest.raises(ValueError):
        safe_join(tmp_path, rel)


def test_safe_join_rejects_symlink_escape(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    vault = tmp_path / "vault"
    vault.mkdir()
    try:
        (vault / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError):
        safe_join(vault, "link/file.md")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows path syntax")
@pytest.mark.parametrize("rel", ["\\\\?\\C:\\x", "\\\\server\\share\\x", "D:file"])
def test_safe_join_rejects_windows_forms(tmp_path: Path, rel: str) -> None:
    with pytest.raises(ValueError):
        safe_join(tmp_path, rel)


@pytest.mark.parametrize(
    "name", ["con", "NUL.txt", "Com1", "lpt9.md", "a:b", "x/y", "a|b", "a ", "a.", "", "a\x07b"]
)
def test_safe_name_rejects(name: str) -> None:
    with pytest.raises(ValueError):
        safe_name(name)


@pytest.mark.parametrize("name", ["Źródła łączności", "Analiza 1", "COM10", "Console"])
def test_safe_name_keeps_valid_names(name: str) -> None:
    assert safe_name(name) == name


def test_slugify_folds_polish_letters() -> None:
    assert slugify("Źródła łączności") == "zrodla-lacznosci"


def test_slugify_caps_length_and_avoids_reserved() -> None:
    assert len(slugify("a" * 200)) == 80
    assert slugify("CON") == "con-x"
    with pytest.raises(ValueError):
        slugify("///")
