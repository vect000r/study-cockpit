from cockpit.citations.parser import parse_answer


def test_marker_after_sentence_attaches_to_it():
    parsed = parse_answer('Heat flows. [[cite:c1|"heat flows from hot"]] Next one.')
    assert [sentence.text for sentence in parsed.sentences] == ["Heat flows.", "Next one."]
    assert parsed.sentences[0].markers[0].chunk_id == "c1"
    assert parsed.sentences[1].markers == []


def test_several_markers_and_mid_sentence_marker():
    parsed = parse_answer('Entropy [[cite:a|"one two three"]] grows [[cite:b|"four five six"]].')
    assert len(parsed.sentences) == 1
    assert [marker.chunk_id for marker in parsed.sentences[0].markers] == ["a", "b"]
    assert parsed.sentences[0].text == "Entropy grows."


def test_escaped_quotes_inside_marker():
    parsed = parse_answer('Said so. [[cite:a|"he said \\"stop now please\\" twice"]]')
    assert parsed.sentences[0].markers[0].quote == 'he said "stop now please" twice'


def test_malformed_marker_counts_as_no_citation():
    parsed = parse_answer('Claim here. [[cite:a|"unterminated quote]]')
    assert all(not sentence.markers for sentence in parsed.sentences)


def test_no_support_reply():
    parsed = parse_answer("  NO_SUPPORT\n")
    assert parsed.no_support and parsed.sentences == []


def test_abbreviations_do_not_split_sentences():
    parsed = parse_answer(
        "Zob. np. rys. 3 i tab. 2, tzn. wg. prof. Nowaka itd. Koniec. See e.g. Fig. 2."
    )
    assert [sentence.text for sentence in parsed.sentences] == [
        "Zob. np. rys. 3 i tab. 2, tzn. wg. prof. Nowaka itd. Koniec.",
        "See e.g. Fig. 2.",
    ]


def test_lines_split_headings_and_list_items():
    parsed = parse_answer("# Title\nIntro:\n- first item\n- second item")
    assert [sentence.text for sentence in parsed.sentences] == [
        "# Title",
        "Intro:",
        "- first item",
        "- second item",
    ]


def test_nul_bytes_in_reply_cannot_forge_slots():
    parsed = parse_answer('Claim one. \x000\x00 and more. [[cite:a|"one two three"]]')
    assert [len(sentence.markers) for sentence in parsed.sentences] == [0, 1]
    assert "\x00" not in "".join(sentence.text for sentence in parsed.sentences)
