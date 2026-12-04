import pytest

from policy_wording_rag.answer import PolicyQA, Settings, best_sentence
from policy_wording_rag.chunking import clause_chunks, window_chunks
from policy_wording_rag.citations import check
from policy_wording_rag.corpus import build_corpus
from policy_wording_rag.retrieval import Retriever, rrf


@pytest.fixture(scope="module")
def clauses():
    return build_corpus()


@pytest.fixture(scope="module")
def qa(clauses):
    return PolicyQA(clauses)


def test_window_chunks_cover_every_clause_and_validate_overlap(clauses):
    windows = window_chunks(clauses, size=40, overlap=10)
    assert {cid for w in windows for cid in w.clauses} == {c.cid for c in clauses}
    with pytest.raises(ValueError):
        window_chunks(clauses, size=10, overlap=10)


@pytest.mark.parametrize("mode", ["bm25", "dense", "hybrid"])
def test_each_mode_finds_the_escape_of_water_clause(clauses, mode):
    hits = Retriever(clause_chunks(clauses), mode).search(
        "escape of water burst pipe excess", k=5, version="LHI-HOME-2024"
    )
    assert "LHI-HOME-2024§3.2" in [h.chunk.id for h in hits]
    assert all(h.chunk.version == "LHI-HOME-2024" for h in hits)


def test_unknown_mode_is_rejected(clauses):
    with pytest.raises(ValueError):
        Retriever(clause_chunks(clauses), "magic")


def test_rrf_rewards_agreement():
    import numpy as np

    fused = rrf([np.array([3.0, 2.0, 1.0]), np.array([1.0, 3.0, 2.0])])
    assert fused.argmax() == 1


@pytest.mark.parametrize(
    ("question", "value", "version"),
    [
        (
            "My pipe burst on 12 June 2024. What is the escape of water excess?",
            "£500",
            "LHI-HOME-2024",
        ),
        ("Escape of water on 1 February 2026: what excess applies?", "£750", "LHI-HOME-2026"),
        ("What wind speed counts as a storm on 31/01/2026?", "55 mph", "LHI-HOME-2025"),
        ("What wind speed counts as a storm on 01/02/2026?", "50 mph", "LHI-HOME-2026"),
        ("How many days can the home be unoccupied in May 2025?", "45 days", "LHI-HOME-2025"),
    ],
)
def test_answers_come_from_the_edition_in_force(qa, question, value, version):
    a = qa.ask(question)
    assert a.kind == "answer"
    assert a.version == version
    assert value in a.text
    assert check(a.text, qa.clauses, version).ok


def test_the_naive_baseline_ignores_the_date(clauses):
    naive = PolicyQA(
        clauses, Settings("naive", chunking="window", mode="bm25", temporal=False, abstain=False)
    )
    versions = {
        naive.ask(f"Escape of water excess on 1 {m} 2023?").version for m in ("May", "June")
    }
    assert versions == {next(iter(versions))}  # same answer whatever the date


def test_undated_question_on_a_changed_fact_asks_for_the_date(qa):
    a = qa.ask("What is the excess for escape of water claims?")
    assert a.kind == "clarify"
    for value in ("£350", "£500", "£750"):
        assert value in a.text


def test_undated_question_on_an_unchanged_fact_is_answered(qa):
    a = qa.ask("What is the most you will pay for any one bicycle?")
    assert a.kind == "answer"
    assert "£750" in a.text


def test_losses_before_the_first_edition_are_refused(qa):
    a = qa.ask("Storm damage on 5 March 2022, what's covered?")
    assert a.kind == "refuse"
    assert "1 April 2023" in a.text


def test_off_topic_questions_are_refused(qa):
    assert qa.ask("Are vet bills for my dog covered?").kind == "refuse"


def test_best_sentence_prefers_the_one_with_an_amount():
    text = (
        "We will pay for food in a freezer spoiled by power failure. "
        "The most we will pay for freezer contents is £500."
    )
    assert best_sentence("how much for food in the freezer", text).endswith("£500.")


def test_citation_checker_catches_bad_citations(qa):
    good = "The excess for escape of water claims is £500. [LHI-HOME-2024§3.2]"
    assert check(good, qa.clauses, "LHI-HOME-2024").ok
    assert check(good, qa.clauses, "LHI-HOME-2025").wrong_version == ("LHI-HOME-2024§3.2",)
    assert check("It is £900. [LHI-HOME-2024§3.2]", qa.clauses).ungrounded == ("£900",)
    assert check("It is £500. [LHI-HOME-2099§3.2]", qa.clauses).unknown == ("LHI-HOME-2099§3.2",)
    assert not check("No citation at all, £500.", qa.clauses).ok
