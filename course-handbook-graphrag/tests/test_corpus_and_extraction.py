import re

from course_handbook_graphrag.corpus import PASS_MARK, build_world
from course_handbook_graphrag.extraction import extract_all, extraction_scores, gold_facts
from course_handbook_graphrag.graph import FactTable
from course_handbook_graphrag.questions import DEV_DEPTS, TEST_DEPTS


def test_world_is_reproducible(world):
    again = build_world(2026)
    assert [p.text for p in again.passages] == [p.text for p in world.passages]
    assert [p.text for p in build_world(1).passages] != [p.text for p in world.passages]


def test_prerequisites_point_one_level_down(world):
    for m in world.modules.values():
        for c in m.prereqs:
            assert world.modules[c].level == m.level - 1


def test_every_entity_has_one_home_passage(world):
    table = FactTable.build(extract_all(world.passages), world.passages)
    for code in world.modules:
        assert code in table.homes
    for p in world.people.values():
        assert table.homes[p.name].startswith("P")
    assert len({p.pid for p in world.passages}) == len(world.passages)


def test_surnames_are_unique_so_short_mentions_resolve(world):
    surnames = [p.last for p in world.people.values()]
    assert len(surnames) == len(set(surnames))


def test_extractor_is_precise_and_misses_only_unseen_phrasings(world):
    s = extraction_scores(world)
    assert s["precision"] == 1.0
    assert (
        0.97 < s["recall"] < 1.0
    )  # the corpus deliberately includes phrasings the rules never saw
    aliases = {f"{p.title} {p.last}": p.name for p in world.people.values()}
    got = {(f.subject, f.relation, aliases.get(f.obj, f.obj)) for f in extract_all(world.passages)}
    missed = gold_facts(world) - got
    assert missed
    # Only the two drifted phrasings are missed: "Before enrolling ..." prerequisites and "Professor
    # X" mentions.
    assert {rel for _, rel, _ in missed} <= {"prereq", "convenor", "head", "director"}


def test_pass_marks_extracted_from_regulation(world):
    facts = {(f.subject, f.obj) for f in extract_all(world.passages) if f.relation == "pass_mark"}
    assert facts == {(f"level:{lv}", str(m)) for lv, m in PASS_MARK.items()}


def test_prerequisites_named_by_title_are_linked_to_codes(world):
    facts = extract_all(world.passages)
    by_title = [p for p in world.passages if p.kind == "module" and "Prerequisite: " in p.text]
    linked = 0
    for p in by_title:
        clause = p.text.split("Prerequisite: ")[1].split(".")[0]
        if not any(ch.isdigit() for ch in clause):
            linked += any(f.pid == p.pid and f.relation == "prereq" for f in facts)
    assert linked > 0


def test_questions_split_by_department_with_gold_support(questions, world):
    dev = [q for q in questions if q.split == "dev"]
    test = [q for q in questions if q.split == "test"]
    assert dev and test
    pids = {p.pid for p in world.passages}
    for q in questions:
        assert set(q.support) <= pids
        assert (q.answer == "REFUSE") == (len(q.support) == 0)

    def codes_in(qs):
        return {c[:3] for q in qs for c in re.findall(r"[A-Z]{3}\d{4}", q.text)}

    assert codes_in(dev) <= set(DEV_DEPTS)
    assert codes_in([q for q in test if q.kind != "missing_module"]) <= set(TEST_DEPTS)
    assert {q.wording for q in test} == {"dev", "paraphrase"}
    assert {q.wording for q in dev} == {"dev"}
