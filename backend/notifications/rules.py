"""Which events tell whom: D-054's readiness defaults (policy D-054.1) and D-059's triggers
(policy D-059.2, P7.5 part 1), each in a preference category (P7.5 part 2,
notifications.preferences: whether its in-app and email copies are required, optional or not
offered; email is copied only while NOTIFICATIONS_EMAIL_ENABLED is on).

A rule turns one event into one notice for one organization workspace. Its people are the
active members of that organization whose role grants the rule's permission when the event
is processed (narrowed to named people when the rule names them); reading the notice later
needs that permission still.

| Rule | Event | Told | Permission | Priority | Category | Receipt |
|---|---|---|---|---|---|---|
| readiness.evidence_submitted | readiness.check_submitted (shared checks only) | organizer | readiness.review | normal | readiness | no |
| readiness.changes_requested | readiness.check_reviewed (changes_requested) | venue | readiness.submit | normal | readiness | no |
| readiness.update_requested | readiness.update_requested | venue | readiness.venue_view | normal | readiness_updates | yes |
| access.approval_needed | access_request.created (role_change, invitation) | who may decide | membership.manage | normal | team_access | no |
| access.role_requested | access_request.created (access_request) | who may decide | membership.manage | normal | team_access | no |
| access.ownership_nominated | access_request.created (ownership_transfer) | the nominee | organization.view | normal | team_access | no |
| access.transfer_approval_needed | access_request.decided (nominee accepted) | who may decide | membership.manage | normal | team_access | no |
| access.nomination_accepted | access_request.decided (nominee accepted) | the nominating owner | organization.view | normal | team_access | no |
| access.request_decided | access_request.decided (approved, declined, canceled) | who asked (and the nominee) | organization.view | normal | team_access | no |
| competition.activated | competition.activated | organizer | competition.view | info | competition_updates | no |
| competition.completed | competition.completed | organizer | competition.view | info | competition_updates | no |
| competition.canceled | competition.canceled | organizer | competition.view | info | competition_updates | no |
| event.canceled | event.canceled (on its own, not with its competition) | organizer | competition.view | info | competition_updates | no |
| event.canceled_at_venue | event.canceled | the hosting venue | organization.view | high | venue_events | no |

"Who may decide" is organizations.selectors.request_parties: the same rule as the Approve
button (never the person who asked or the member concerned; a second owner for privileged
roles and ownership). Whoever decided is never told of their own decision. Once a request is
decided, its "waits for you" notices are retracted (no longer counted as unread).

Not notified: event started, completed or abandoned and times corrected (day-of facts in the
activity feed), archived competitions, invitations (the invitee gets the invitation email).
Still to come: fixture triggers with receipt deadlines (P6, P7.5 part 3), failed or overdue
mandatory checks (P12.14). Text holds names only: never addresses, the update request's
message, a requester's reason or a reviewer's note (Doc 04 §07).
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any

from competitions import events as competition_events
from competitions.selectors import competition_names, event_names, event_venue_organizations
from organizations import events as org_events
from organizations.selectors import RequestParties, organization_names, request_parties
from outbox.services import DeliveredEvent
from platform_core.events import EventType
from readiness import events as readiness_events
from readiness.selectors import check_titles, readiness_labels

from .models import Priority

# The policy of the readiness rules (D-054, version 1); notices keep the version they were built under.
POLICY_VERSION = "D-054.1"
# D-059's triggers (policy version 2).
POLICY_V2 = "D-059.2"


@dataclass(frozen=True)
class Text:
    title: str
    body: str


def _readiness_target(event: DeliveredEvent) -> tuple[str, str]:
    """The readiness record, in the recipient's own workspace."""
    return ("readiness", str(event.payload["readiness_id"]))


@dataclass(frozen=True)
class Rule:
    name: str
    event: EventType
    permission: str
    priority: str
    acknowledgment: bool
    # What the notice is about (supersession key).
    source: Callable[[DeliveredEvent], tuple[str, str]]
    text: Callable[[DeliveredEvent], Text]
    # The preference category (notifications.preferences): whether in-app and email copies are
    # required, optional or not offered.
    category: str
    # The payload field naming the organization (public UUID) to tell...
    audience: str = ""
    # ...or a lookup of it (None: nobody to tell, no notice).
    organization: Callable[[DeliveredEvent], str | None] | None = None
    # Only these accounts (internal IDs) among the permitted members; None: no notice at all.
    people: Callable[[DeliveredEvent], Collection[int] | None] | None = None
    # Keep a "no eligible recipient" row when nobody can be told (Doc 04 keeps the denominator).
    # Off for notices to named people, where nobody left to tell is not a failure.
    keep_unreached: bool = True
    # Where opening the notice leads (a record the recipient's workspace can open).
    target: Callable[[DeliveredEvent], tuple[str, str]] = _readiness_target
    applies: Callable[[dict[str, Any]], bool] = lambda payload: True
    policy: str = POLICY_VERSION
    # Rules whose active notices about the same source this one retracts (they no longer need anyone).
    retracts: tuple[str, ...] = ()

    def organization_of(self, event: DeliveredEvent) -> str | None:
        if self.organization is not None:
            return self.organization(event)
        value = event.payload.get(self.audience)
        return str(value) if value else None


# --- Readiness (D-054) ------------------------------------------------------------


def _labels(event: DeliveredEvent) -> tuple[str, str, str]:
    """(event name, venue name, organizer name) for a readiness payload, with neutral fallbacks."""
    payload = event.payload
    event_name, venue = readiness_labels([payload["readiness_id"]]).get(
        payload["readiness_id"], ("an event", "The venue")
    )
    organizer = organization_names([payload["organizer_id"]]).get(payload["organizer_id"], "The organizer")
    return event_name, venue, organizer


def _check(event: DeliveredEvent) -> str:
    return check_titles([event.payload["check_id"]]).get(event.payload["check_id"], "a readiness check")


def _evidence_submitted(event: DeliveredEvent) -> Text:
    event_name, venue, _ = _labels(event)
    return Text(f"Evidence submitted: {_check(event)}", f"{venue} submitted evidence for {event_name}. Review it.")


def _changes_requested(event: DeliveredEvent) -> Text:
    event_name, _, organizer = _labels(event)
    return Text(
        f"Changes requested: {_check(event)}",
        f"{organizer} asked for changes to this check for {event_name}. The reason is on the check.",
    )


def _update_requested(event: DeliveredEvent) -> Text:
    payload = event.payload
    _, venue, organizer = _labels(event)
    name = event_names([payload["event_id"]]).get(payload["event_id"], "an event")
    return Text(
        f"Update requested for {name}",
        f"{organizer} asked {venue} to update its readiness. Open it to read the request, then confirm you received it.",
    )


# --- Team & Access (D-059: requests and approvals, normal, in-app) ---------------------


def _parties(event: DeliveredEvent) -> RequestParties | None:
    return request_parties(event.payload["request_id"])


def _request(event: DeliveredEvent) -> tuple[str, str]:
    return ("access_request", str(event.payload["request_id"]))


def _roles_text(names: tuple[str, ...]) -> str:
    if not names:
        return "a role"
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _deciders(event: DeliveredEvent) -> Collection[int] | None:
    """Who may decide now; no notice once the request is closed (it was processed late)."""
    parties = _parties(event)
    return parties.decider_ids if parties is not None and parties.is_open else None


def _nominee(event: DeliveredEvent) -> Collection[int] | None:
    parties = _parties(event)
    if parties is None or not parties.is_open or parties.member_id is None:
        return None
    return [parties.member_id]


def _nominating_owner(event: DeliveredEvent) -> Collection[int] | None:
    parties = _parties(event)
    return [parties.requester_id] if parties is not None and parties.requester_id is not None else None


def _told_of_outcome(event: DeliveredEvent) -> Collection[int] | None:
    """Who asked, and the nominee of an ownership transfer; never whoever decided."""
    parties = _parties(event)
    if parties is None:
        return None
    people = {parties.requester_id}
    if parties.kind == "ownership_transfer":
        people.add(parties.member_id)
    return {p for p in people if p is not None and p != parties.decided_by_id} or None


def _unknown_request() -> Text:
    return Text("Access request", "Open Team & Access to see it.")


def _approval_needed(event: DeliveredEvent) -> Text:
    parties = _parties(event)
    if parties is None:
        return _unknown_request()
    roles = _roles_text(parties.roles)
    if parties.kind == "invitation":
        return Text(
            "Approval needed: an invitation",
            f"{parties.requester} invited {parties.person} as {roles}. Approve or decline it in Team & Access.",
        )
    return Text(
        f"Approval needed: roles for {parties.person}",
        f"{parties.requester} gave {parties.person} {roles}. Approve or decline it in Team & Access.",
    )


def _role_requested(event: DeliveredEvent) -> Text:
    parties = _parties(event)
    if parties is None:
        return _unknown_request()
    return Text(
        f"Role request from {parties.person}",
        f"{parties.person} asked for {_roles_text(parties.roles)}. "
        "Approve or decline it in Team & Access within 72 hours.",
    )


def _ownership_nominated(event: DeliveredEvent) -> Text:
    parties = _parties(event)
    if parties is None:
        return _unknown_request()
    return Text(
        f"You're nominated as owner of {parties.organization}",
        f"{parties.requester} asked you to take over as owner. Accept or decline it in Team & Access.",
    )


def _transfer_approval_needed(event: DeliveredEvent) -> Text:
    parties = _parties(event)
    if parties is None:
        return _unknown_request()
    return Text(
        f"Approval needed: ownership to {parties.person}",
        f"{parties.person} accepted {parties.requester}'s nomination as owner. Approve or decline it in Team & Access.",
    )


def _nomination_accepted(event: DeliveredEvent) -> Text:
    parties = _parties(event)
    if parties is None:
        return _unknown_request()
    return Text(
        f"{parties.person} accepted ownership",
        "The transfer now waits for a second owner's approval.",
    )


def _request_decided(event: DeliveredEvent) -> Text:
    parties = _parties(event)
    if parties is None:
        return _unknown_request()
    subject = {
        "role_change": f"The role change for {parties.person}",
        "invitation": f"The invitation for {parties.person}",
        "access_request": "Your role request",
        "ownership_transfer": f"The ownership transfer to {parties.person}",
    }.get(parties.kind, "An access request")
    status = parties.status
    if status == "approved":
        body = f"{parties.decided_by} approved it."
    elif status == "declined":
        body = f"{parties.decided_by} declined it. Open Team & Access for details."
    elif parties.decided_by_id is None:
        body = "It expired before anyone decided. It can be asked again."
    elif parties.decided_by_id == parties.requester_id:
        body = f"{parties.decided_by} withdrew it."
    else:
        body = "It no longer applied: the member's access changed before the decision."
    return Text(f"{subject} was {status}", body)


# --- Competitions and events (D-059: information, in-app; a cancellation tells the venue) ---


def _competition(event: DeliveredEvent) -> tuple[str, str]:
    return ("competition", str(event.payload["competition_id"]))


def _competition_name(event: DeliveredEvent) -> str:
    competition = str(event.payload["competition_id"])
    return competition_names([competition]).get(competition, "A competition")


def _event_name(event: DeliveredEvent) -> str:
    event_id = str(event.payload["event_id"])
    return event_names([event_id]).get(event_id, "An event")


def _activated(event: DeliveredEvent) -> Text:
    return Text(f"Competition active: {_competition_name(event)}", "It moved from Draft to Active.")


def _completed(event: DeliveredEvent) -> Text:
    return Text(f"Competition completed: {_competition_name(event)}", "Every event in it has finished.")


def _competition_canceled(event: DeliveredEvent) -> Text:
    count = int(event.payload.get("canceled_events") or 0)
    if count == 0:
        body = "None of its events were still to come."
    elif count == 1:
        body = "1 event that had not started was canceled with it."
    else:
        body = f"{count} events that had not started were canceled with it."
    return Text(f"Competition canceled: {_competition_name(event)}", body)


def _event_canceled(event: DeliveredEvent) -> Text:
    name = _event_name(event)
    return Text(f"Event canceled: {name}", f"{name} in {_competition_name(event)} was canceled before it started.")


def _event_canceled_at_venue(event: DeliveredEvent) -> Text:
    name = _event_name(event)
    organizer_id = str(event.payload["organization_id"])
    organizer = organization_names([organizer_id]).get(organizer_id, "The organizer")
    return Text(
        f"Event canceled: {name}",
        f"{organizer} canceled {name} ({_competition_name(event)}). It will not take place at your venue.",
    )


def _hosting_venue(event: DeliveredEvent) -> str | None:
    event_id = str(event.payload["event_id"])
    return event_venue_organizations([event_id]).get(event_id)


_ACCESS: dict[str, Any] = {
    "permission": "membership.manage",
    "priority": Priority.NORMAL,
    "acknowledgment": False,
    "source": _request,
    "target": _request,
    "audience": "organization_id",
    "category": "team_access",
    "policy": POLICY_V2,
}
_ACCESS_TO_PERSON: dict[str, Any] = {**_ACCESS, "permission": "organization.view", "keep_unreached": False}


def _nominee_accepted(payload: dict[str, Any]) -> bool:
    return payload.get("kind") == "ownership_transfer" and payload.get("status") == "pending"


_COMPETITION_INFO: dict[str, Any] = {
    "permission": "competition.view",
    "priority": Priority.INFO,
    "acknowledgment": False,
    "target": _competition,
    "audience": "organization_id",
    "category": "competition_updates",
    "policy": POLICY_V2,
}

RULES: tuple[Rule, ...] = (
    Rule(
        name="readiness.evidence_submitted",
        event=readiness_events.READINESS_CHECK_SUBMITTED,
        audience="organizer_id",
        permission="readiness.review",
        priority=Priority.NORMAL,
        acknowledgment=False,
        source=lambda e: ("readiness_check", str(e.payload["check_id"])),
        text=_evidence_submitted,
        category="readiness",
        applies=lambda payload: bool(payload.get("shared")),
    ),
    Rule(
        name="readiness.changes_requested",
        event=readiness_events.READINESS_CHECK_REVIEWED,
        audience="venue_id",
        permission="readiness.submit",
        priority=Priority.NORMAL,
        acknowledgment=False,
        source=lambda e: ("readiness_check", str(e.payload["check_id"])),
        text=_changes_requested,
        category="readiness",
        applies=lambda payload: payload.get("state") == "changes_requested",
    ),
    Rule(
        name="readiness.update_requested",
        event=readiness_events.READINESS_UPDATE_REQUESTED,
        audience="venue_id",
        permission="readiness.venue_view",
        priority=Priority.NORMAL,
        acknowledgment=True,
        source=lambda e: ("update_request", str(e.payload["request_id"])),
        text=_update_requested,
        category="readiness_updates",
    ),
    Rule(
        name="access.approval_needed",
        event=org_events.ACCESS_REQUEST_CREATED,
        text=_approval_needed,
        people=_deciders,
        applies=lambda payload: payload.get("kind") in {"role_change", "invitation"},
        **_ACCESS,
    ),
    Rule(
        name="access.role_requested",
        event=org_events.ACCESS_REQUEST_CREATED,
        text=_role_requested,
        people=_deciders,
        applies=lambda payload: payload.get("kind") == "access_request",
        **_ACCESS,
    ),
    Rule(
        name="access.ownership_nominated",
        event=org_events.ACCESS_REQUEST_CREATED,
        text=_ownership_nominated,
        people=_nominee,
        applies=lambda payload: payload.get("kind") == "ownership_transfer",
        **_ACCESS_TO_PERSON,
    ),
    Rule(
        name="access.transfer_approval_needed",
        event=org_events.ACCESS_REQUEST_DECIDED,
        text=_transfer_approval_needed,
        people=_deciders,
        applies=_nominee_accepted,
        retracts=("access.ownership_nominated",),
        **_ACCESS,
    ),
    Rule(
        name="access.nomination_accepted",
        event=org_events.ACCESS_REQUEST_DECIDED,
        text=_nomination_accepted,
        people=_nominating_owner,
        applies=_nominee_accepted,
        **_ACCESS_TO_PERSON,
    ),
    Rule(
        name="access.request_decided",
        event=org_events.ACCESS_REQUEST_DECIDED,
        text=_request_decided,
        people=_told_of_outcome,
        applies=lambda payload: payload.get("status") in {"approved", "declined", "canceled"},
        retracts=(
            "access.approval_needed",
            "access.role_requested",
            "access.ownership_nominated",
            "access.transfer_approval_needed",
        ),
        **_ACCESS_TO_PERSON,
    ),
    Rule(
        name="competition.activated",
        event=competition_events.COMPETITION_ACTIVATED,
        source=_competition,
        text=_activated,
        **_COMPETITION_INFO,
    ),
    Rule(
        name="competition.completed",
        event=competition_events.COMPETITION_COMPLETED,
        source=_competition,
        text=_completed,
        **_COMPETITION_INFO,
    ),
    Rule(
        name="competition.canceled",
        event=competition_events.COMPETITION_CANCELED,
        source=_competition,
        text=_competition_canceled,
        **_COMPETITION_INFO,
    ),
    Rule(
        name="event.canceled",
        event=competition_events.EVENT_CANCELED,
        source=lambda e: ("event", str(e.payload["event_id"])),
        text=_event_canceled,
        # Canceled with its competition: the competition's own notice says so once.
        applies=lambda payload: not payload.get("cause"),
        **_COMPETITION_INFO,
    ),
    Rule(
        name="event.canceled_at_venue",
        event=competition_events.EVENT_CANCELED,
        organization=_hosting_venue,
        permission="organization.view",
        priority=Priority.HIGH,
        acknowledgment=False,
        source=lambda e: ("event", str(e.payload["event_id"])),
        target=lambda e: ("event", str(e.payload["event_id"])),
        text=_event_canceled_at_venue,
        category="venue_events",
        policy=POLICY_V2,
    ),
)


def rules_for(event_type: str) -> list[Rule]:
    return [rule for rule in RULES if rule.event.name == event_type]
