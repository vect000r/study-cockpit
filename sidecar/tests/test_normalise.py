from cockpit.citations.normalise import normalise


def test_polish_letters_are_kept():
    assert normalise("Zażółć  gęślą\tjaźń")[0] == "Zażółć gęślą jaźń"


def test_decomposed_letters_compose():
    assert normalise("za\u017co\u0301\u0142c")[0] == "za\u017c\u00f3\u0142c"


def test_line_end_hyphenation_is_joined():
    assert normalise("informa-\n  tion rocks")[0] == "information rocks"


def test_inline_hyphen_is_kept():
    assert normalise("well-known")[0] == "well-known"


def test_quotes_dashes_ligatures_and_soft_hyphens():
    assert normalise("\u201ca\u2019b\u201d \u2013 \ufb01nd co\u00adop")[0] == '"a\'b" - find coop'


def test_index_map_points_back_to_original():
    text = "a  \ufb01x"
    norm, offsets = normalise(text)
    assert norm == "a fix"
    assert [text[offset] for offset in offsets][-1] == "x"
    assert offsets[2] == offsets[3] == 3
