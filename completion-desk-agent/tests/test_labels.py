import pytest
from hypothesis import given
from hypothesis import strategies as st

from completion_desk_agent.errors import Mismatch, PlanError
from completion_desk_agent.labels import Label, Source, full_label

labels = st.builds(
    Label,
    st.frozensets(st.sampled_from(Source), min_size=1),
    st.none() | st.frozensets(st.sampled_from(["client", "lender", "hmrc"])),
    st.frozensets(st.sampled_from(["a", "b"])),
)


@given(labels, labels, labels)
def test_joining_only_ever_makes_a_label_stricter(a, b, c):
    joined = a.join(b)
    assert joined == b.join(a)
    assert a.join(b).join(c) == a.join(b.join(c)) == a.join(b, c)
    assert joined.sources >= a.sources
    for reader in ("client", "lender", "hmrc", "stranger"):
        assert joined.allows(reader) == (a.allows(reader) and b.allows(reader))


EMAIL = 'email = latest_email(case_ref="PM-0001", party="client")\n'
READ = 'said = read(email.body, "Has their bank changed?", "yes_no")\n'


@pytest.mark.parametrize(
    "line",
    [
        "x = email.subject + '!'",
        "x = f'Re: {email.subject}'",
        "x = email.subject == 'hello'",
        "x = [email.subject]",
        "x = count(list_emails(case_ref='PM-0001'))",
        "x = 1 if email.subject == 'hello' else 2",
        "x = not email.subject",
        "x = True or email.subject == 'a'",
        "x = [1, 2][count(list_emails(case_ref='PM-0001')) - 3]",
        "x = has_verified_account(case_ref='PM-0001', party=read(email.body, 'Who?', 'text'))",
    ],
)
def test_outside_data_stays_outside_however_it_is_used(desk, line):
    desk.answers["text"] = "lender"
    assert full_label(desk.run(EMAIL + line)["x"]).outside


@pytest.mark.parametrize("answer", [True, False])
def test_a_branch_gives_away_its_condition(desk, answer):
    desk.answers["yes_no"] = answer
    names = desk.run(EMAIL + READ + "x = 1\nif said:\n    x = 2\nelse:\n    y = 3")
    assert names["x"].label.outside  # also when the branch that sets x was not taken


def test_a_loop_over_emails_marks_what_it_counts(desk):
    names = desk.run("n = 0\nfor e in list_emails(case_ref='PM-0001'):\n    n = n + 1\nm = 1")
    assert names["n"].value == 3
    assert names["n"].label.outside
    assert not names["m"].label.outside


def test_each_field_of_a_case_has_its_own_readers(desk):
    names = desk.run(
        "case = get_case(case_ref='PM-0001')\na = case.address\nb = case.mortgage_advance"
        "\nc = f'{case.address}: {money(case.mortgage_advance)}'"
    )
    assert names["a"].label.allows("estate_agent")
    assert not names["b"].label.allows("estate_agent")
    assert not names["c"].label.allows("estate_agent")
    assert names["c"].label.allows("lender")


def test_confirm_returns_the_firms_own_figure(desk):
    plan = EMAIL + (
        "case = get_case(case_ref='PM-0001')\n"
        "said = read(email.body, 'How much?', 'amount')\n"
        "x = confirm(said, against=case.agent_fee)"
    )
    desk.answers["amount"] = desk.case.amounts["agent_fee"]
    assert not desk.run(plan)["x"].label.outside
    desk.answers["amount"] += 1
    with pytest.raises(Mismatch):
        desk.run(plan)


@pytest.mark.parametrize(
    "line",
    [
        "x = confirm(said, against=said)",
        "if said:\n    x = confirm(1, against=1)",
        "x = read(email.body, email.subject, 'text')",
    ],
)
def test_confirm_and_read_cannot_be_steered_from_outside(desk, line):
    desk.answers["yes_no"] = True
    with pytest.raises(PlanError):
        desk.run(EMAIL + READ + line)
