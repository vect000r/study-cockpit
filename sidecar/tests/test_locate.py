from chunk_fixtures import make_chunk
from cockpit.citations.locate import locate


def test_quote_in_first_block_gives_its_page_and_boxes():
    locations = locate(make_chunk(), "Heat flows from hot")
    assert [(item.page, item.bboxes) for item in locations] == [(3, [[1.0, 2.0, 3.0, 4.0]])]


def test_quote_in_second_block():
    locations = locate(make_chunk(), "other way around")
    assert [item.page for item in locations] == [4]


def test_quote_spanning_blocks_returns_both():
    locations = locate(make_chunk(), "cold ones, never the other way")
    assert [item.page for item in locations] == [3, 4]


def test_missing_quote_has_no_location():
    assert locate(make_chunk(), "not in there at all") == []
