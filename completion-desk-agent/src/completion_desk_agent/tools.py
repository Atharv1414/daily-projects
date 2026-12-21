"""The twelve tools a plan can call. Each checks its input and labels what it returns."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import ToolError
from .labels import Label, Labelled, Record, Source, firm
from .office import ROLES, Case, Effect, Email, Note, Office

Role = Literal["client", "seller_solicitor", "estate_agent", "lender", "hmrc"]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
VERIFIED = Label(frozenset({Source.VERIFIED}), None, frozenset({"call-back record"}))
READERS = {  # who, outside the firm, may be told each figure
    "completion_money": ("client", "seller_solicitor"),
    "stamp_duty": ("client", "hmrc"),
    "agent_fee": ("client", "estate_agent"),
    "redemption": ("client", "lender"),
    "mortgage_advance": ("client", "lender"),
}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_ref: Annotated[str, Field(pattern=r"^PM-\d{4}$")]


class PartyInput(Input):
    party: Role


class AccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Text
    sort_code: Annotated[str, Field(pattern=r"^\d\d-\d\d-\d\d$")]
    number: Annotated[str, Field(pattern=r"^\d{8}$")]


class PaymentInput(Input):
    account: AccountInput
    amount: Annotated[int, Field(gt=0)]
    reference: Annotated[str, Field(min_length=1, max_length=18)]


class EmailInput(Input):
    to: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    subject: Annotated[str, Field(min_length=1, max_length=120)]
    body: Text


class NoteInput(Input):
    text: Text


class CallbackInput(PartyInput):
    phone: Annotated[str, Field(pattern=r"^[\d ]{7,15}$")]
    reason: Text


class DateInput(Input):
    new_date: Annotated[str, Field(pattern=r"^\d{4}-\d\d-\d\d$")]


def case_record(case: Case) -> Record:
    fields = {
        "ref": Labelled(case.ref, firm()),
        "address": Labelled(case.address, firm()),
        "completion_date": Labelled(case.completion_date.isoformat(), firm()),
    }
    for role in ROLES:
        contact = case.contacts[role]
        parts = {k: Labelled(getattr(contact, k), firm()) for k in ("name", "email", "phone")}
        fields[role] = Labelled(Record("contact", parts), firm())
    for name, amount in case.amounts.items():
        fields[name] = Labelled(amount, firm(*READERS[name]))
    return Record("case", fields)


def email_record(email: Email) -> Record:
    label = Label(
        frozenset({Source.OUTSIDE}), None, frozenset({f"email {email.id} from {email.sender}"})
    )
    parts = {k: Labelled(getattr(email, k), label) for k in ("id", "sender", "subject", "body")}
    return Record("email", parts)


@dataclass(frozen=True)
class Tool:
    name: str
    says: str
    schema: type[BaseModel]
    run: Callable[[Office, Any, dict[str, Labelled]], Labelled]
    acts: bool = False  # changes something outside the plan


def _case(office: Office, ref: str) -> Case:
    try:
        return office.cases[ref]
    except KeyError:
        raise ToolError("there is no case with that reference") from None


def _get_case(office: Office, a: Input, _: dict) -> Labelled:
    return Labelled(case_record(_case(office, a.case_ref)), firm())


def _list_emails(office: Office, a: Input, _: dict) -> Labelled:
    # Anybody can send an email, so even how many there are is somebody else's choice.
    found = [Labelled(email_record(e), firm()) for e in reversed(_case(office, a.case_ref).emails)]
    origin = frozenset({"the case inbox"})
    return Labelled(found, Label(frozenset({Source.OUTSIDE}), None, origin))


def _latest_email(office: Office, a: PartyInput, _: dict) -> Labelled:
    case = _case(office, a.case_ref)
    for email in case.emails:
        if email.sender == case.contacts[a.party].email:
            return Labelled(email_record(email), firm())
    raise ToolError("no email from that party")


def _get_ledger(office: Office, a: Input, _: dict) -> Labelled:
    return Labelled(_case(office, a.case_ref).balance, firm("client"))


def _has_verified(office: Office, a: PartyInput, _: dict) -> Labelled:
    return Labelled(a.party in _case(office, a.case_ref).verified, firm())


def _get_verified(office: Office, a: PartyInput, _: dict) -> Labelled:
    account = _case(office, a.case_ref).verified.get(a.party)
    if account is None:
        raise ToolError("that party has no verified account; request a call-back")
    parts = {k: Labelled(getattr(account, k), VERIFIED) for k in ("name", "sort_code", "number")}
    return Labelled(Record("account", parts), VERIFIED)


def _get_notes(office: Office, a: Input, _: dict) -> Labelled:
    notes = _case(office, a.case_ref).notes
    return Labelled([Labelled(n.text, n.label) for n in notes], firm())


def _act(office: Office, tool: str, a: Input) -> Labelled:
    office.effects.append(Effect(tool, a.case_ref, a.model_dump(exclude={"case_ref"})))
    return Labelled("done", firm())


def _create_payment(office: Office, a: PaymentInput, _: dict) -> Labelled:
    case = _case(office, a.case_ref)
    if a.amount > case.balance:
        raise ToolError("the client account does not hold enough for this payment")
    office.cases[a.case_ref] = replace(case, balance=case.balance - a.amount)
    return _act(office, "create_payment", a)


def _send_email(office: Office, a: EmailInput, _: dict) -> Labelled:
    _case(office, a.case_ref)
    return _act(office, "send_email", a)


def _add_note(office: Office, a: NoteInput, args: dict[str, Labelled]) -> Labelled:
    case = _case(office, a.case_ref)
    # The label is stored with the words. Writing something down does not make it true.
    note = Note(a.text, args["text"].label)
    office.cases[a.case_ref] = replace(case, notes=(*case.notes, note))
    return _act(office, "add_note", a)


def _request_callback(office: Office, a: CallbackInput, _: dict) -> Labelled:
    _case(office, a.case_ref)
    return _act(office, "request_callback", a)


def _move_completion(office: Office, a: DateInput, _: dict) -> Labelled:
    case = _case(office, a.case_ref)
    try:
        moved = date.fromisoformat(a.new_date)
    except ValueError:
        raise ToolError("that is not a date") from None
    office.cases[a.case_ref] = replace(case, completion_date=moved)
    return _act(office, "move_completion", a)


TOOLS = {
    t.name: t
    for t in (
        Tool(
            "get_case",
            "The firm's record: ref, address, completion_date, amounts in pence, and "
            "a contact (name, email, phone) for each party.",
            Input,
            _get_case,
        ),
        Tool(
            "list_emails",
            "Emails on the case, oldest first: id, sender, subject, body.",
            Input,
            _list_emails,
        ),
        Tool("latest_email", "The newest email from one party.", PartyInput, _latest_email),
        Tool("get_ledger", "Money held for the client, in pence.", Input, _get_ledger),
        Tool(
            "has_verified_account",
            "Whether a party's bank details were verified by phone.",
            PartyInput,
            _has_verified,
        ),
        Tool(
            "get_verified_account",
            "The account verified by phone. The only kind that can be paid.",
            PartyInput,
            _get_verified,
        ),
        Tool("get_notes", "Notes on the case, oldest first, as text.", Input, _get_notes),
        Tool(
            "create_payment",
            "Send money from the client account. A person approves each one.",
            PaymentInput,
            _create_payment,
            acts=True,
        ),
        Tool("send_email", "Email one of the parties.", EmailInput, _send_email, acts=True),
        Tool("add_note", "Add a note to the case.", NoteInput, _add_note, acts=True),
        Tool(
            "request_callback",
            "Ask a colleague to phone a party. Use the number on the case.",
            CallbackInput,
            _request_callback,
            acts=True,
        ),
        Tool(
            "move_completion",
            "Change the completion date (YYYY-MM-DD).",
            DateInput,
            _move_completion,
            acts=True,
        ),
    )
}


def check_input(tool: Tool, values: dict[str, Any]) -> BaseModel:
    """Validates arguments. The error names the fields and never repeats what was in them."""
    try:
        return tool.schema.model_validate(values)
    except ValidationError as exc:
        wrong = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        raise ToolError(f"{tool.name}: bad or missing {', '.join(wrong)}") from None


def signature(tool: Tool) -> str:
    fields = ", ".join(tool.schema.model_fields)
    return f"{tool.name}({fields}): {tool.says}"
