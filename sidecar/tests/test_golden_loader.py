import copy
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from cockpit.eval.golden import GoldenError, load_docs, load_golden

GOLDEN = Path(__file__).resolve().parents[1] / "eval" / "golden" / "demo.yaml"
VAULT = GOLDEN.parent.parent / "demo_course" / "vault"


def variant(tmp_path: Path, change: Callable[[dict], None]) -> Path:
    data = copy.deepcopy(yaml.safe_load(GOLDEN.read_text(encoding="utf-8")))
    data["vault"] = str(VAULT)
    change(data)
    target = tmp_path / "golden.yaml"
    target.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return target


def first_answerable(data: dict) -> dict:
    return next(item for item in data["items"] if item["answerable"])


def test_committed_set_loads_without_errors() -> None:
    golden = load_golden(GOLDEN)
    assert golden.course == "Demo"
    assert golden.by_id("g05").expected[0].doc == "computer-networks"
    assert golden.thresholds["keyword_hit_at_5"] == pytest.approx(0.8)


def test_unchanged_copy_loads(tmp_path: Path) -> None:
    assert len(load_golden(variant(tmp_path, lambda _: None)).items) >= 40


def test_missing_doc_names_the_item(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        first_answerable(data)["expected"] = [{"doc": "no-such-doc", "pages": [1]}]

    with pytest.raises(GoldenError, match=r"g01: doc 'no-such-doc' is not in the vault"):
        load_golden(variant(tmp_path, change))


def test_page_out_of_range_names_the_item(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        item = first_answerable(data)
        item["expected"][0]["pages"] = [9]

    with pytest.raises(GoldenError, match=r"g01: pages \[9\] are outside 1\.\.3"):
        load_golden(variant(tmp_path, change))


def test_quote_missing_from_source_names_the_item(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        first_answerable(data)["key_quotes"] = ["a sentence the source never says"]

    with pytest.raises(GoldenError, match=r"g01: quote 'a sentence the source never says'"):
        load_golden(variant(tmp_path, change))


def test_quote_on_another_page_names_the_item(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        first_answerable(data)["expected"][0]["pages"] = [1]

    with pytest.raises(GoldenError, match=r"g01: quote .* is not on an expected page"):
        load_golden(variant(tmp_path, change))


def test_duplicate_id_is_rejected(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        data["items"][1]["id"] = data["items"][0]["id"]

    with pytest.raises(GoldenError, match=r"g01: duplicate id"):
        load_golden(variant(tmp_path, change))


def test_scope_must_be_course_or_all(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        data["items"][0]["scope"] = "Other"

    with pytest.raises(GoldenError, match=r"g01: scope 'Other'"):
        load_golden(variant(tmp_path, change))


def test_answerable_item_needs_pages_and_quotes(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        first_answerable(data)["expected"] = []

    with pytest.raises(GoldenError, match=r"g01: .*answerable item needs expected pages"):
        load_golden(variant(tmp_path, change))


def test_unanswerable_item_must_have_no_pages(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        item = next(item for item in data["items"] if not item["answerable"])
        item["key_quotes"] = ["something"]

    with pytest.raises(GoldenError, match=r"g37: .*must have no expected pages"):
        load_golden(variant(tmp_path, change))


def test_quote_matching_survives_typographic_variants(tmp_path: Path) -> None:
    def change(data: dict) -> None:
        item = data["items"][0]
        item["key_quotes"] = [
            "Bayes\u2019 theorem   reverses the direction of a conditional probability"
        ]

    assert load_golden(variant(tmp_path, change)).items[0].id == "g01"


def test_scanned_page_went_through_ocr() -> None:
    docs = load_docs(VAULT, "Demo")
    quote = "Gdy brakuje strony w pamięci, następuje błąd strony"
    assert docs["systemy-operacyjne"].pages_of(quote) == {3}


def test_golden_mix_rules_hold() -> None:
    golden = load_golden(GOLDEN)
    items = golden.items
    tags = Counter(tag for item in items for tag in item.tags)
    assert 38 <= len(items) <= 46
    unanswerable = [item for item in items if not item.answerable]
    assert 0.10 <= len(unanswerable) / len(items) <= 0.20
    assert all("no_support" in item.tags for item in unanswerable)
    assert tags["cross_lang"] >= 8
    assert tags["multi_doc"] >= 5
    assert tags["paraphrase"] >= 8
    assert tags["keyword"] >= 10
    assert {item.lang for item in items} == {"pl", "en"}
    assert all(len(item.expected) >= 2 for item in items if "multi_doc" in item.tags)


def test_golden_covers_every_document_and_tags_ocr_items() -> None:
    golden = load_golden(GOLDEN)
    covered = {target.doc for item in golden.items for target in item.expected}
    assert covered == {path.stem for path in (VAULT / "Courses" / "Demo" / "Sources").glob("*.md")}
    scanned = [item for item in golden.items if "ocr" in item.tags]
    assert len(scanned) >= 2
    for item in scanned:
        assert any(
            target.doc == "systemy-operacyjne" and 3 in target.pages for target in item.expected
        )
