from chunk_fixtures import make_chunk
from cockpit.citations.models import AnswerStatus, Reason
from cockpit.citations.parser import parse_answer
from cockpit.citations.policy import apply_policy

CHUNKS = {"c1": make_chunk()}


def run(reply: str, allowed=None):
    return apply_policy(parse_answer(reply), CHUNKS, allowed)


def test_good_invented_and_uncited_sentences():
    result = run(
        'Heat moves to colder bodies. [[cite:c1|"flows from hot bodies to cold"]]\n'
        'Entropy always drops in closed systems. [[cite:c1|"entropy always drops in closed"]]\n'
        "Everyone agrees this is the second law of thermodynamics."
    )
    assert result.status is AnswerStatus.answered
    assert len(result.segments) == 1
    assert result.segments[0].citations[0].locations[0].page == 3
    assert [item.reason for item in result.dropped] == [Reason.not_found, Reason.no_citation]


def test_headings_list_intros_and_short_sentences_pass_without_marker():
    result = run(
        '# Heat\nKey points:\nSee below.\nHeat moves out. [[cite:c1|"flows from hot bodies"]]'
    )
    assert [segment.text for segment in result.segments] == [
        "# Heat",
        "Key points:",
        "See below.",
        "Heat moves out.",
    ]
    assert result.dropped == []


def test_refused_when_no_claim_is_verified():
    result = run("# Heat\nHeat always rises in every closed system.")
    assert result.status is AnswerStatus.refused
    assert result.segments == []
    assert len(result.dropped) == 1


def test_no_support_is_refused():
    assert run("NO_SUPPORT").status is AnswerStatus.refused


def test_out_of_scope_citation_is_dropped():
    result = run('Heat flows to cold. [[cite:c1|"flows from hot bodies"]]', allowed={"c2"})
    assert result.status is AnswerStatus.refused
    assert result.dropped[0].reason is Reason.out_of_scope
