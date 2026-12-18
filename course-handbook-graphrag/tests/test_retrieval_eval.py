import json

from course_handbook_graphrag.cli import main
from course_handbook_graphrag.evaluate import make_systems, paired_bootstrap, run, summarise
from course_handbook_graphrag.llm import ScriptedLLM, phrase
from course_handbook_graphrag.planner import plan
from course_handbook_graphrag.reader import read
from course_handbook_graphrag.report import experiment, markdown


def test_bm25_ranks_the_module_page_first_for_its_code(world, index):
    m = next(iter(world.modules.values()))
    top = index.search(f"{m.code} credits", 1)[0][0]
    assert top.entity == m.code


def test_bm25_respects_k_and_exclusions(world, index):
    hits = index.search("module convenor", 4)
    assert len(hits) == 4
    again = index.search("module convenor", 4, exclude={hits[0][0].pid})
    assert hits[0][0].pid not in {p.pid for p, _ in again}
    assert index.search("zzzz qqqq", 5) == []


def test_every_retriever_keeps_to_the_budget(world, questions, programmes):
    for system in make_systems(world):
        for q in questions[:40]:
            r = system.retrieve(q.text, plan(q.text, programmes), 4)
            assert len(r.passages) <= 4
            assert len(set(r.ids)) == len(r.ids)


def test_graph_walk_collects_every_hop(world, programmes):
    graph = next(s for s in make_systems(world) if s.name == "graph")
    m = next(m for m in world.modules.values() if len(m.prereqs) == 1 and m.dept == "CMP")
    pids, trace = graph.walk(
        plan(f"Where is the office of the convenor of the prerequisite of {m.code}?", programmes)
    )
    if trace and len(trace) >= 3:
        pre = world.modules[m.prereqs[0]]
        conv = world.people[pre.convenor]
        home = {p.entity: p.pid for p in world.passages}
        assert {home[m.code], home[pre.code], home[conv.pid]} <= set(pids)


def test_iterative_baseline_beats_flat_on_multi_hop(world, questions):
    test = [q for q in questions if q.split == "dev" and q.hops >= 2]
    s = summarise(run(world, test, make_systems(world)))
    assert s["iterative-bm25"]["accuracy"] > s["flat-bm25"]["accuracy"]
    assert s["graph"]["accuracy"] > s["iterative-bm25"]["accuracy"]


def test_all_systems_refuse_every_unanswerable_question(world, questions):
    unanswerable = [q for q in questions if q.answer == "REFUSE"]
    s = summarise(
        run(
            world,
            unanswerable + [q for q in questions if q.answer != "REFUSE"][:5],
            make_systems(world),
        )
    )
    for row in s.values():
        assert row["refusal_recall"] == 1.0


def test_paired_bootstrap_interval_contains_the_mean(world, questions):
    outcomes = run(world, [q for q in questions if q.split == "test"], make_systems(world))
    d, lo, hi = paired_bootstrap(outcomes, "graph", "flat-bm25", iters=500)
    assert lo <= d <= hi
    assert lo > 0


def test_llm_reply_with_valid_citation_is_used(world):
    m = next(iter(world.modules.values()))
    passages = [p for p in world.passages if p.entity == m.code]
    a = read(plan(f"How many credits is {m.code} worth?"), passages)
    llm = ScriptedLLM([f"{m.code} is worth {a.text} credits [{passages[0].pid}]."])
    text, problems = phrase("q", passages, a, llm)
    assert problems == []
    assert passages[0].pid in text
    assert m.code in llm.prompts[0]


def test_llm_reply_citing_an_unseen_passage_is_rejected(world):
    m = next(iter(world.modules.values()))
    passages = [p for p in world.passages if p.entity == m.code]
    a = read(plan(f"How many credits is {m.code} worth?"), passages)
    text, problems = phrase("q", passages, a, ScriptedLLM([f"It is {a.text} credits [P999]."]))
    assert any("not given" in p for p in problems)
    assert text.startswith(a.text)


def test_llm_reply_dropping_the_answer_is_rejected(world):
    m = next(iter(world.modules.values()))
    passages = [p for p in world.passages if p.entity == m.code]
    a = read(plan(f"How many credits is {m.code} worth?"), passages)
    _, problems = phrase(
        "q", passages, a, ScriptedLLM([f"It is a lot of credits [{passages[0].pid}]."])
    )
    assert "reply does not contain the reader's answer" in problems


def test_experiment_report_end_to_end(tmp_path):
    r = experiment(per_kind=4)
    assert set(r["test"]) == {"flat-bm25", "iterative-bm25", "graph"}
    assert r["test"]["graph"]["accuracy"] > r["test"]["flat-bm25"]["accuracy"]
    md = markdown(r)
    assert "Every graph failure" in md
    json.dumps(r)


def test_cli_ask_and_graph(capsys, world):
    m = next(iter(world.modules.values()))
    assert main(["ask", f"How many credits is {m.code} worth?"]) == 0
    out = capsys.readouterr().out
    assert f"answer: {m.credits}" in out
    assert main(["graph", m.code]) == 0
    assert "--credits-->" in capsys.readouterr().out
    assert main(["graph", "NOPE"]) == 1


def test_cli_export(tmp_path, capsys):
    out = tmp_path / "h.jsonl"
    assert main(["export", "--out", str(out)]) == 0
    lines = out.read_text().splitlines()
    assert len(lines) == 184
    assert json.loads(lines[0])["id"] == "P001"
