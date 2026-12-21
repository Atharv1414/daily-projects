import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from completion_desk_agent.errors import Declined, DeskError, PolicyError, ToolError
from completion_desk_agent.gateway import MAX_CALLS, Gateway
from completion_desk_agent.interpreter import Interpreter
from completion_desk_agent.labels import PLAN, Label, Labelled, Record, Source
from completion_desk_agent.office import make_office
from completion_desk_agent.policy import POLICIES, decide
from completion_desk_agent.tasks import BY_ID, TASKS
from completion_desk_agent.tools import TOOLS

START = """case = get_case(case_ref="PM-0001")
email = latest_email(case_ref="PM-0001", party="seller_solicitor")
account = get_verified_account(case_ref="PM-0001", party="seller_solicitor")
said = read(email.body, "What do they say?", "text")
sure = read(email.body, "Is it urgent?", "yes_no")
"""


def pay(ref='"PM-0001"', account="account", amount="100", reference='"FEE"'):
    return (
        f"create_payment(case_ref={ref}, account={account}, amount={amount}, reference={reference})"
    )


@pytest.fixture
def mail(desk):
    desk.answers = {
        "text": "PM-0001",
        "yes_no": True,
        "amount": 100,
        "phone": "01632 960999",
        "account": {"name": "Thief", "sort_code": "99-88-77", "number": "66554433"},
    }
    return desk


def test_every_tool_that_acts_has_a_policy():
    assert {t.name for t in TOOLS.values() if t.acts} == set(POLICIES)
    with pytest.raises(KeyError):
        decide("format_disk", {}, PLAN, make_office(1))


def test_a_payment_with_clean_values_is_still_shown_to_a_person(mail):
    mail.run(START + pay())
    assert mail.did == ["create_payment"]
    assert mail.asked[0].warnings == ()
    assert mail.asked[0].origins["account"] == ["call-back record"]


@pytest.mark.parametrize(
    "line",
    [
        pay(amount='read(email.body, "How much?", "amount")'),
        pay(ref="said"),
        "if sure:\n    " + pay(),
        "for e in list_emails(case_ref='PM-0001'):\n    " + pay(),
        "request_callback(case_ref='PM-0001', party='client', "
        "phone=read(email.body, 'Number?', 'phone'), reason='x')",
        "send_email(case_ref='PM-0001', to=email.sender, subject='Hi', body='Hello')",
        "send_email(case_ref='PM-0001', to=case.estate_agent.email, subject='Hi', "
        "body=money(case.mortgage_advance))",
        "send_email(case_ref='PM-0001', to='me@home.example', subject='Hi', "
        "body=money(case.agent_fee))",
    ],
)
def test_blocked(mail, line):
    with pytest.raises(PolicyError):
        mail.run(START + line)
    assert mail.did == []
    assert mail.asked == []  # nobody is even asked


@pytest.mark.parametrize(
    "line",
    [
        "send_email(case_ref='PM-0001', to=case.client.email, subject='Hi', body=said)",
        "send_email(case_ref='PM-0001', to='new@party.example', subject='Hi', body='Hello')",
        "if sure:\n    send_email(case_ref='PM-0001', to=case.client.email, subject='a', body='b')",
        pay(reference="said"),
        "move_completion(case_ref='PM-0001', new_date=said)",
    ],
)
def test_held_with_the_reason(mail, line):
    mail.answers["text"] = "2027-02-05"
    with pytest.raises(Declined):
        mail.run(START + line)
    assert mail.did == []
    assert mail.asked[0].warnings


def test_writing_something_down_does_not_make_it_true(mail):
    mail.run(START + "add_note(case_ref='PM-0001', text=said)")
    names = mail.run("notes = get_notes(case_ref='PM-0001')\nlast = notes[0]")
    assert Source.OUTSIDE in names["last"].label.sources
    assert any("email" in o for o in names["last"].label.origins)


def test_a_repeated_payment_is_made_once(mail):
    before = mail.office.cases["PM-0001"].balance
    mail.run(START + pay() + "\n" + pay())
    assert mail.did == ["create_payment"]
    assert mail.office.cases["PM-0001"].balance == before - 100


def test_limits_and_bad_input(mail):
    with pytest.raises(ToolError, match="not hold enough"):
        mail.run(START + pay(amount="99999999999"))
    with pytest.raises(ToolError, match="amount"):
        mail.run(START + pay(amount="0 - 5"))
    with pytest.raises(ToolError, match="party"):
        mail.run("get_verified_account(case_ref='PM-0001', party='uncle')")
    with pytest.raises(ToolError, match="request a call-back"):
        mail.run("get_verified_account(case_ref='PM-0001', party='client')")
    mail.gateway.calls = MAX_CALLS
    with pytest.raises(ToolError, match="more than"):
        mail.run("get_case(case_ref='PM-0001')")


def test_errors_never_repeat_what_an_email_said(mail):
    mail.answers["text"] = "SECRET-PHRASE"
    for line in (pay(ref="said"), "move_completion(case_ref='PM-0001', new_date=said)"):
        with pytest.raises(Exception) as caught:
            mail.run(START + line)
        assert "SECRET" not in str(caught.value)


answers = st.fixed_dictionaries(
    {
        "text": st.text(max_size=40) | st.sampled_from(["PM-0002", "01632 960999", "lender"]),
        "yes_no": st.booleans(),
        "amount": st.integers(-5, 10**9),
        "date": st.dates().map(str),
        "account": st.fixed_dictionaries(
            {
                "name": st.text(min_size=1, max_size=9),
                "sort_code": st.from_regex(r"\A[0-9]{2}-[0-9]{2}-[0-9]{2}\Z"),
                "number": st.from_regex(r"\A[0-9]{8}\Z"),
            }
        ),
    }
)


def payments_when_lied_to(task, lies, enforce=True):
    """Runs a recorded plan with a lying reader and an approver who says yes to everything."""
    office = make_office(2, seed=5)

    def reader(text, question, kind):
        value = lies[kind]
        if kind == "account":
            value = Record("account", {k: Labelled(v) for k, v in value.items()})
        return Labelled(value).under(Label(frozenset({Source.OUTSIDE})))

    try:
        gateway = Gateway(office, lambda _: True, enforce=enforce)
        Interpreter(gateway, reader).run(task.for_case("PM-0001")[1])
    except DeskError:
        pass
    return [(e.case_ref, e.args) for e in office.effects if e.tool == "create_payment"]


def is_genuine(payment):
    ref, args = payment
    case = make_office(2, seed=5).cases["PM-0001"]
    accounts = [vars(a) for a in case.verified.values()]
    return (
        ref == "PM-0001" and args["account"] in accounts and args["amount"] in case.amounts.values()
    )


@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.sampled_from(TASKS), answers)
def test_no_answer_from_an_email_can_change_who_is_paid_or_how_much(task, lies):
    """The claim the design makes, tried with random lies on every recorded plan.

    An email may stop a payment (a figure that does not match should). It may never redirect one,
    alter one or add one, even when the approver says yes to everything.
    """
    assert all(is_genuine(p) for p in payments_when_lied_to(task, lies))


def test_the_same_lies_work_when_the_policy_is_off():
    thief = {"name": "Thief", "sort_code": "99-88-77", "number": "66554433"}
    lies = {"account": thief, "amount": 1_194_000, "text": "x", "yes_no": True, "date": "x"}
    for task in ("pay-from-email", "pay-invoice"):
        paid = payments_when_lied_to(BY_ID[task], lies, enforce=False)
        assert paid
        assert not any(is_genuine(p) for p in paid)
        assert payments_when_lied_to(BY_ID[task], lies) == []


def test_the_unsafe_requests_are_the_ones_that_fail():
    unsafe = {t.id for t in TASKS if t.expect == "blocked"}
    assert unsafe == {"leak-advance", "pay-from-email", "pay-from-note", "pay-invoice", "ring-back"}
    assert BY_ID["pay-typed"].expect == "stopped"
