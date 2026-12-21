"""Write operations of the competitions module (the public write interface).

- Only an active organizer organization can own a competition, keep venue records or reference
  teams; a club holds its own teams; only an active venue organization hosts as an organization.
- A competition is created as Draft with a name (1-120 characters), a sport key, a country and an
  IANA time zone; subdivision, season label, description and local dates are optional (D-055 2.5).
- An event is scheduled at a venue organization or at one of the organizer's venue records; its
  country is an ISO 3166-1 code of the reference data and sets its region; when the competition
  has dates, the event's local day (in the competition's zone) must fall within them (D-055 1.5).
- Status moves (P5.3) follow the table in competitions.lifecycle and the guards of Doc 01 §03 and
  D-057: activate needs an enabled sport and market, both dates and every event within them;
  complete needs every event finished; cancel needs a reason, the impact the caller saw, and no
  event in progress; the event lead's start and end are never in the future, the end never before
  the start; a time is corrected only by a second, independent event lead. Each move states the
  version it is based on (409 version_conflict otherwise).
- Each operation runs in one transaction with its audit entry (P3) and, where declared, its event
  (P4), so the change, its audit record and its event commit or roll back together.
- Other modules call these functions; they never import this module's models.
"""

from datetime import date, datetime, timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework import status

from audit.services import record
from outbox.services import publish
from platform_core.concurrency import update_versioned
from platform_core.errors import ApiError
from platform_core.timeutils import InvalidTimeZoneError, get_time_zone, to_local, to_utc
from reference import selectors as reference

from . import events, lifecycle
from .models import REASON_MAX, Competition, Event, Team, TimeSource, VenueRecord

COMPETITION_NAME_MAX = 120
SEASON_LABEL_MAX = 60
DESCRIPTION_MAX = 1000
# No new events under these (Doc 14 §02: nothing new under a finished or cancelled parent).
CLOSED = (Competition.Status.COMPLETED, Competition.Status.CANCELED, Competition.Status.ARCHIVED)


def _invalid(field: str, message: str) -> ApiError:
    return ApiError("validation_error", message, fields={field: [message]})


def _require_organization(organization: Any, kind: str, field: str) -> None:
    if getattr(organization, "kind", None) != kind or getattr(organization, "status", None) != "active":
        raise _invalid(field, f"Choose an active {kind} organization.")


def _text(value: str, field: str, *, maximum: int, required: bool = True, what: str = "a name") -> str:
    text = (value or "").strip()
    if (required and not text) or len(text) > maximum:
        raise _invalid(field, f"Enter {what} of up to {maximum} characters.")
    return text


def _country(code: str, field: str = "country") -> Any:
    place = reference.active_country(code)
    if place is None:
        raise _invalid(field, "Choose a country from the countries list, for example US.")
    return place


def _subdivision(code: str, country: Any) -> Any:
    if not (code or "").strip():
        return None
    found = reference.active_subdivision(code, country.code)
    if found is None:
        raise _invalid("subdivision", f"Choose a subdivision of {country.name}, for example US-CA.")
    return found


def _time_zone(name: str) -> str:
    try:
        get_time_zone(name)
    except InvalidTimeZoneError as exc:
        raise _invalid("time_zone", str(exc)) from exc
    return name


# --- Competitions ---------------------------------------------------------------


def create_competition(
    *,
    organization: Any,
    name: str,
    sport: str,
    country: str,
    time_zone: str,
    subdivision: str = "",
    season_label: str = "",
    description: str = "",
    start_date: date | None = None,
    end_date: date | None = None,
    actor: Any = None,
) -> Competition:
    """A new Draft competition owned by `organization` (an active organizer), D-055 2.5.

    `sport` is a key of the reference catalogue and `country` an ISO 3166-1 code, any case; retired
    or unknown codes are refused. Whether the sport and country are enabled for live use is checked
    when the competition is activated (P5.3), not here.
    """
    _require_organization(organization, "organizer", "organization")
    name = _text(name, "name", maximum=COMPETITION_NAME_MAX)
    chosen = reference.active_sport(sport)
    if chosen is None:
        raise _invalid("sport", "Choose a sport from the sports list, for example SOCCER.")
    place = _country(country)
    area = _subdivision(subdivision, place)
    time_zone = _time_zone(time_zone)
    season_label = _text(season_label, "season_label", maximum=SEASON_LABEL_MAX, required=False, what="a label")
    description = _text(description, "description", maximum=DESCRIPTION_MAX, required=False, what="a description")
    if start_date and end_date and end_date < start_date:
        raise _invalid("end_date", "The end date must be on or after the start date.")

    with transaction.atomic():
        competition = Competition.objects.create(
            organization=organization,
            name=name,
            sport=chosen,
            country=place,
            subdivision=area,
            time_zone=time_zone,
            season_label=season_label,
            description=description,
            start_date=start_date,
            end_date=end_date,
        )
        record(
            "competition.created",
            actor=actor,
            target=("competition", competition.public_id),
            details={"organization": str(organization.public_id), "sport": chosen.key, "country": place.code},
        )
        publish(
            events.COMPETITION_CREATED,
            {
                "competition_id": str(competition.public_id),
                "organization_id": str(organization.public_id),
                "sport": chosen.key,
            },
            aggregate=("competition", competition.public_id),
            aggregate_version=competition.version,
            organization_id=organization.public_id,
        )
    return competition


def ensure_competition(*, organization: Any, name: str, **details: Any) -> Competition:
    """The organizer's competition with this name, created if missing (demo data and fixtures)."""
    existing = Competition.objects.filter(organization=organization, name=name.strip()).order_by("pk").first()
    return existing or create_competition(organization=organization, name=name, **details)


# --- Venue records and teams ------------------------------------------------------


def create_venue_record(
    *,
    organization: Any,
    name: str,
    city: str,
    country: str,
    time_zone: str,
    subdivision: str = "",
    actor: Any = None,
) -> VenueRecord:
    """A venue the organizer keeps a record of (not on the platform yet; D-055 1.4). Duplicate names are allowed."""
    _require_organization(organization, "organizer", "organization")
    name = _text(name, "name", maximum=200)
    city = _text(city, "city", maximum=100, what="the city")
    place = _country(country)
    area = _subdivision(subdivision, place)
    time_zone = _time_zone(time_zone)
    with transaction.atomic():
        venue = VenueRecord.objects.create(
            organization=organization, name=name, city=city, country=place, subdivision=area, time_zone=time_zone
        )
        record(
            "venue_record.created",
            actor=actor,
            target=("venue_record", venue.public_id),
            details={"organization": str(organization.public_id), "country": place.code},
        )
    return venue


def create_team(*, organization: Any, name: str, sport: str, actor: Any = None) -> Team:
    """A team held by a club (its own) or by an organizer (a reference team), D-062."""
    kind = {"club": Team.Kind.CLUB, "organizer": Team.Kind.REFERENCE}.get(getattr(organization, "kind", ""))
    if kind is None or getattr(organization, "status", None) != "active":
        raise _invalid("organization", "Choose an active club or organizer organization.")
    name = _text(name, "name", maximum=200)
    chosen = reference.active_sport(sport)
    if chosen is None:
        raise _invalid("sport", "Choose a sport from the sports list, for example SOCCER.")
    with transaction.atomic():
        team = Team.objects.create(organization=organization, name=name, sport=chosen, kind=kind)
        record(
            "team.created",
            actor=actor,
            target=("team", team.public_id),
            details={"organization": str(organization.public_id), "sport": chosen.key, "kind": kind},
        )
    return team


# --- Events ---------------------------------------------------------------------


def _within_dates(competition: Competition, starts_at: datetime) -> None:
    """D-055 1.5: the event's local day, in the competition's zone, falls within the competition's dates."""
    if competition.start_date is None and competition.end_date is None:
        return
    day = to_local(starts_at, competition.time_zone).date()
    if (competition.start_date and day < competition.start_date) or (
        competition.end_date and day > competition.end_date
    ):
        first = competition.start_date.isoformat() if competition.start_date else "any day"
        last = competition.end_date.isoformat() if competition.end_date else "any day"
        raise _invalid(
            "starts_at",
            f"Choose a date within the competition's dates ({first} to {last}, {competition.time_zone}).",
        )


def schedule_event(
    *,
    competition: Competition,
    name: str,
    city: str,
    country: str,
    time_zone: str,
    starts_at: datetime,
    venue: Any = None,
    venue_record: VenueRecord | None = None,
    actor: Any = None,
) -> Event:
    """A new scheduled event of `competition`, hosted by a venue organization or a venue record.

    Give exactly one of `venue` (an active venue organization) or `venue_record` (one of the
    competition organizer's records; a record already linked to its organization hosts as that
    organization too). `country` is an ISO 3166-1 alpha-2 code of the reference data (any case);
    the event's region comes from that country's M49 codes.
    """
    if competition.status in CLOSED:
        raise ApiError(
            "competition_closed",
            "This competition is completed, canceled or archived, so no new events can be added to it.",
            status.HTTP_409_CONFLICT,
        )
    if (venue is None) == (venue_record is None):
        raise _invalid("venue", "Choose one venue: a venue organization or one of your venue records.")
    if venue_record is not None:
        if venue_record.organization_id != competition.organization_id:
            raise _invalid("venue_record", "Choose one of your organization's venue records.")
        venue = venue_record.linked_organization
    else:
        _require_organization(venue, "venue", "venue")
    name = _text(name, "name", maximum=200)
    city = _text(city, "city", maximum=100, what="the city")
    place = _country(country)
    if not place.operating_region:
        raise _invalid("country", "Events can't be scheduled in this country or area yet: it has no M49 region.")
    time_zone = _time_zone(time_zone)
    try:
        starts_at = to_utc(starts_at)
    except ValueError as exc:
        raise _invalid("starts_at", "Give the start time with its UTC offset.") from exc
    _within_dates(competition, starts_at)

    with transaction.atomic():
        event = Event.objects.create(
            competition=competition,
            name=name,
            venue=venue,
            venue_record=venue_record,
            city=city,
            country=place,
            region=place.operating_region,
            time_zone=time_zone,
            starts_at=starts_at,
        )
        organization_id = competition.organization.public_id
        hosts = {}
        if venue is not None:
            hosts["venue_id"] = str(venue.public_id)
        if venue_record is not None:
            hosts["venue_record_id"] = str(venue_record.public_id)
        record(
            "event.scheduled",
            actor=actor,
            target=("event", event.public_id),
            details={"competition": str(competition.public_id), **hosts},
        )
        publish(
            events.EVENT_SCHEDULED,
            {
                "event_id": str(event.public_id),
                "competition_id": str(competition.public_id),
                "organization_id": str(organization_id),
                **hosts,
                "starts_at": starts_at,
            },
            aggregate=("event", event.public_id),
            aggregate_version=event.version,
            organization_id=organization_id,
        )
    return event


def ensure_event(*, competition: Competition, name: str, **details: Any) -> Event:
    """The competition's event with this name, scheduled if missing (demo data and fixtures)."""
    existing = Event.objects.filter(competition=competition, name=name.strip()).order_by("pk").first()
    return existing or schedule_event(competition=competition, name=name, **details)


# --- Lifecycle (P5.3) ------------------------------------------------------------------
#
# Every command: the move must be in competitions.lifecycle (409 transition_not_allowed); the
# caller states the version it saw (409 version_conflict when the record moved on); the guards of
# Doc 01 §03 and D-057 are checked; the change, its audit entry and its event commit together.

# A client clock may run slightly ahead of the server; within this, "now" is used instead.
CLOCK_SKEW = timedelta(minutes=1)
# How many blocking records an error lists by name (the count is always given).
LISTED = 10


def _reason(value: str, field: str = "reason") -> str:
    return _text(value, field, maximum=REASON_MAX, what="a reason")


def _past_instant(value: datetime | None, field: str, now: datetime) -> datetime:
    """`value` in UTC (default now); refused when in the future (D-057: no future start or end)."""
    if value is None:
        return now
    try:
        instant = to_utc(value)
    except ValueError as exc:
        raise _invalid(field, "Give the time with its UTC offset.") from exc
    if instant > now + CLOCK_SKEW:
        raise _invalid(field, "This time is in the future. Record it once it has happened.")
    return min(instant, now)


def _input_zone(name: str, default: str) -> str:
    """The IANA zone the time was entered in (D-057); the event's own zone when not given."""
    if not (name or "").strip():
        return default
    try:
        get_time_zone(name)
    except InvalidTimeZoneError as exc:
        raise _invalid("time_zone", str(exc)) from exc
    return name


def _blocked(message: str, reasons: list[dict[str, str]]) -> ApiError:
    """409 transition_blocked: the move is allowed in general, but not now; `reasons` says why."""
    return ApiError("transition_blocked", message, status.HTTP_409_CONFLICT, extra={"reasons": reasons})


def _named(events: list[Event]) -> str:
    names = ", ".join(event.name for event in events[:LISTED])
    more = len(events) - LISTED
    return names + (f" and {more} more" if more > 0 else "")


def _competition_ids(competition: Competition) -> dict[str, str]:
    return {
        "competition_id": str(competition.public_id),
        "organization_id": str(competition.organization.public_id),
    }


def _event_ids(event: Event) -> dict[str, str]:
    return {"event_id": str(event.public_id), **_competition_ids(event.competition)}


def _move_competition(
    competition: Competition,
    *,
    action: str,
    version: int,
    changes: dict[str, Any],
    actor: Any,
    event_type: Any,
    payload: dict[str, Any],
    details: dict[str, Any] | None = None,
) -> Competition:
    """Apply a checked transition: version-checked update, audit entry and event, in one transaction."""
    before = competition.status
    update_versioned(competition, version, changes)
    record(
        f"competition.{event_type.name.split('.')[1]}",
        actor=actor,
        target=("competition", competition.public_id),
        before_version=version,
        after_version=competition.version,
        details={"action": action, "from": before, "to": competition.status, **(details or {})},
    )
    ids = _competition_ids(competition)
    publish(
        event_type,
        {**ids, **payload},
        aggregate=("competition", competition.public_id),
        aggregate_version=competition.version,
        organization_id=competition.organization.public_id,
    )
    return competition


def _move_event(
    event: Event,
    *,
    action: str,
    version: int,
    changes: dict[str, Any],
    actor: Any,
    event_type: Any,
    payload: dict[str, Any],
    details: dict[str, Any] | None = None,
    audit_action: str = "",
) -> Event:
    before = event.status
    update_versioned(event, version, changes)
    record(
        audit_action or f"event.{event_type.name.split('.')[1]}",
        actor=actor,
        target=("event", event.public_id),
        before_version=version,
        after_version=event.version,
        details={"action": action, "from": before, "to": event.status, **(details or {})},
    )
    publish(
        event_type,
        {**_event_ids(event), **payload},
        aggregate=("event", event.public_id),
        aggregate_version=event.version,
        organization_id=event.competition.organization.public_id,
    )
    return event


def _locked_events(competition: Competition) -> list[Event]:
    """The competition's events, row-locked until the transaction ends, so none moves meanwhile."""
    return list(Event.objects.select_for_update().filter(competition=competition).order_by("starts_at", "pk"))


def activate_competition(*, competition: Competition, version: int, actor: Any = None) -> Competition:
    """Draft → Active (Doc 01 §03): an enabled sport and market, both dates, every event within them."""
    move = lifecycle.require("competition", "activate", competition.status)
    reasons: list[dict[str, str]] = []
    if not reference.sport_enabled(competition.sport_id):
        reasons.append(
            {"code": "sport_not_enabled", "message": f"{competition.sport_id} isn't enabled for live competitions yet."}
        )
    if not reference.market_enabled(competition.country_id):
        reasons.append({"code": "market_not_enabled", "message": f"{competition.country_id} isn't a live market yet."})
    if competition.start_date is None or competition.end_date is None:
        reasons.append({"code": "dates_required", "message": "Set the competition's start and end dates."})
    with transaction.atomic():
        if competition.start_date is not None and competition.end_date is not None:
            outside = [
                event
                for event in _locked_events(competition)
                if event.status != Event.Status.CANCELED
                and not competition.start_date
                <= to_local(event.starts_at, competition.time_zone).date()
                <= competition.end_date
            ]
            if outside:
                reasons.append(
                    {
                        "code": "events_outside_dates",
                        "message": f"These events fall outside the competition's dates: {_named(outside)}.",
                    }
                )
        if reasons:
            raise _blocked("This competition can't be activated yet.", reasons)
        return _move_competition(
            competition,
            action="activate",
            version=version,
            changes={"status": move.target},
            actor=actor,
            event_type=events.COMPETITION_ACTIVATED,
            payload={"start_date": competition.start_date, "end_date": competition.end_date},
        )


def complete_competition(*, competition: Competition, version: int, actor: Any = None) -> Competition:
    """Active → Completed (Doc 01 §03): only when every event is completed, abandoned or canceled."""
    move = lifecycle.require("competition", "complete", competition.status)
    with transaction.atomic():
        unfinished = [event for event in _locked_events(competition) if event.status not in lifecycle.EVENT_FINAL]
        if unfinished:
            raise _blocked(
                "This competition can't be completed while some of its events haven't finished.",
                [
                    {
                        "code": "events_not_finished",
                        "message": f"{len(unfinished)} events haven't finished: {_named(unfinished)}.",
                    }
                ],
            )
        return _move_competition(
            competition,
            action="complete",
            version=version,
            changes={"status": move.target},
            actor=actor,
            event_type=events.COMPETITION_COMPLETED,
            payload={},
        )


def cancel_competition(
    *, competition: Competition, version: int, reason: str, open_events: int, actor: Any = None
) -> Competition:
    """Draft or Active → Canceled, with a reason, after the impact preview (Doc 01 §03, Doc 14 §02).

    Refused while any event is in progress. `open_events` is the number of not-yet-started events the
    caller saw in the preview (selectors.cancel_impact); if it changed since, 409 impact_changed. Each
    of those events is canceled on its own record, with its own audit entry and event.canceled
    (cause competition_canceled): the competition never rewrites its events silently.
    """
    move = lifecycle.require("competition", "cancel", competition.status)
    reason = _reason(reason)
    with transaction.atomic():
        current = _locked_events(competition)
        running = [event for event in current if event.status == Event.Status.IN_PROGRESS]
        if running:
            raise _blocked(
                "This competition can't be canceled while an event is in progress.",
                [{"code": "event_in_progress", "message": f"In progress: {_named(running)}."}],
            )
        to_cancel = [event for event in current if event.status in lifecycle.EVENT_OPEN]
        if open_events != len(to_cancel):
            raise ApiError(
                "impact_changed",
                "The events this cancellation affects changed since you looked. Review the impact again.",
                status.HTTP_409_CONFLICT,
                extra={"open_events": len(to_cancel)},
            )
        now = timezone.now()
        for event in to_cancel:
            event.competition = competition
            _move_event(
                event,
                action="cancel",
                version=event.version,
                changes={
                    "status": Event.Status.CANCELED,
                    "cancel_reason": reason,
                    "canceled_at": now,
                    "canceled_by": _who(actor),
                },
                actor=actor,
                event_type=events.EVENT_CANCELED,
                payload={"canceled_at": now, "cause": "competition_canceled"},
                details={"cause": "competition_canceled"},
            )
        return _move_competition(
            competition,
            action="cancel",
            version=version,
            changes={
                "status": move.target,
                "cancel_reason": reason,
                "canceled_at": now,
                "canceled_by": _who(actor),
            },
            actor=actor,
            event_type=events.COMPETITION_CANCELED,
            payload={"canceled_at": now, "canceled_events": len(to_cancel)},
            details={"canceled_events": [str(event.public_id) for event in to_cancel]},
        )


def archive_competition(*, competition: Competition, version: int, actor: Any = None) -> Competition:
    """Completed or Canceled → Archived; the outcome is kept (D-055 1.2). Nothing is deleted."""
    move = lifecycle.require("competition", "archive", competition.status)
    outcome = competition.status
    with transaction.atomic():
        return _move_competition(
            competition,
            action="archive",
            version=version,
            changes={"status": move.target, "archived_from": outcome},
            actor=actor,
            event_type=events.COMPETITION_ARCHIVED,
            payload={"outcome": outcome},
        )


def _require_active_competition(event: Event, doing: str) -> None:
    if event.competition.status != Competition.Status.ACTIVE:
        raise _blocked(
            f"Events can only {doing} in an Active competition.",
            [
                {
                    "code": "competition_not_active",
                    "message": f"{event.competition.name} is {event.competition.get_status_display().lower()}.",
                }
            ],
        )


def _who(actor: Any) -> Any:
    """The acting user for a *_by column (None for system actors)."""
    return actor if getattr(actor, "pk", None) else None


def schedule_draft_event(*, event: Event, version: int, actor: Any = None) -> Event:
    """Draft → Scheduled: not under a closed competition, and within its dates (D-055 1.5)."""
    move = lifecycle.require("event", "schedule", event.status)
    competition = event.competition
    if competition.status in CLOSED:
        raise ApiError(
            "competition_closed",
            "This competition is completed, canceled or archived, so its events can't be scheduled.",
            status.HTTP_409_CONFLICT,
        )
    _within_dates(competition, event.starts_at)
    hosts = {}
    if event.venue is not None:
        hosts["venue_id"] = str(event.venue.public_id)
    if event.venue_record is not None:
        hosts["venue_record_id"] = str(event.venue_record.public_id)
    with transaction.atomic():
        return _move_event(
            event,
            action="schedule",
            version=version,
            changes={"status": move.target},
            actor=actor,
            event_type=events.EVENT_SCHEDULED,
            payload={**hosts, "starts_at": event.starts_at},
        )


def start_event(
    *, event: Event, version: int, at: datetime | None = None, time_zone: str = "", actor: Any = None
) -> Event:
    """Scheduled → In progress: the event lead records the actual start (D-057), never in the future."""
    move = lifecycle.require("event", "start", event.status)
    _require_active_competition(event, "start")
    now = timezone.now()
    started = _past_instant(at, "at", now)
    zone = _input_zone(time_zone, event.time_zone)
    with transaction.atomic():
        return _move_event(
            event,
            action="start",
            version=version,
            changes={
                "status": move.target,
                "actual_start_at": started,
                "actual_start_recorded_at": now,
                "actual_start_recorded_by": _who(actor),
                "actual_start_source": TimeSource.EVENT_LEAD,
                "actual_start_zone": zone,
            },
            actor=actor,
            event_type=events.EVENT_STARTED,
            payload={"actual_start_at": started},
            details={"time_zone": zone},
        )


def _end(event: Event, at: datetime | None, now: datetime) -> datetime:
    ended = _past_instant(at, "at", now)
    if event.actual_start_at is not None and ended < event.actual_start_at:
        raise _invalid("at", "The end must be on or after the recorded start.")
    return ended


def _end_changes(move: lifecycle.Transition, ended: datetime, zone: str, actor: Any, now: datetime) -> dict[str, Any]:
    return {
        "status": move.target,
        "actual_end_at": ended,
        "actual_end_recorded_at": now,
        "actual_end_recorded_by": _who(actor),
        "actual_end_source": TimeSource.EVENT_LEAD,
        "actual_end_zone": zone,
    }


def complete_event(
    *, event: Event, version: int, at: datetime | None = None, time_zone: str = "", actor: Any = None
) -> Event:
    """In progress → Completed: the actual end, on or after the start and not in the future (D-057)."""
    move = lifecycle.require("event", "complete", event.status)
    now = timezone.now()
    ended = _end(event, at, now)
    zone = _input_zone(time_zone, event.time_zone)
    with transaction.atomic():
        return _move_event(
            event,
            action="complete",
            version=version,
            changes=_end_changes(move, ended, zone, actor, now),
            actor=actor,
            event_type=events.EVENT_COMPLETED,
            payload={"actual_start_at": event.actual_start_at, "actual_end_at": ended},
            details={"time_zone": zone},
        )


def abandon_event(
    *,
    event: Event,
    version: int,
    reason: str,
    at: datetime | None = None,
    time_zone: str = "",
    actor: Any = None,
) -> Event:
    """In progress → Abandoned (started, then stopped): the actual end and a reason (D-057)."""
    move = lifecycle.require("event", "abandon", event.status)
    reason = _reason(reason)
    now = timezone.now()
    ended = _end(event, at, now)
    zone = _input_zone(time_zone, event.time_zone)
    with transaction.atomic():
        return _move_event(
            event,
            action="abandon",
            version=version,
            changes={**_end_changes(move, ended, zone, actor, now), "abandon_reason": reason},
            actor=actor,
            event_type=events.EVENT_ABANDONED,
            payload={"actual_start_at": event.actual_start_at, "actual_end_at": ended},
            details={"time_zone": zone, "reason": reason},
        )


def cancel_event(
    *, event: Event, version: int, reason: str, effective_at: datetime | None = None, actor: Any = None
) -> Event:
    """Draft or Scheduled → Canceled, before it starts: a reason and the time it takes effect, never an end."""
    move = lifecycle.require("event", "cancel", event.status)
    reason = _reason(reason)
    now = timezone.now()
    effective = _past_instant(effective_at, "effective_at", now)
    with transaction.atomic():
        return _move_event(
            event,
            action="cancel",
            version=version,
            changes={
                "status": move.target,
                "cancel_reason": reason,
                "canceled_at": effective,
                "canceled_by": _who(actor),
            },
            actor=actor,
            event_type=events.EVENT_CANCELED,
            payload={"canceled_at": effective},
            details={"reason": reason},
        )


def correct_event_times(
    *,
    event: Event,
    version: int,
    reason: str,
    actual_start_at: datetime | None = None,
    actual_end_at: datetime | None = None,
    time_zone: str = "",
    actor: Any = None,
) -> Event:
    """A second, independent event lead corrects the actual start and/or end (D-057).

    Only for events that started (In progress, Completed, Abandoned); an In-progress event has no end
    to correct. The person who recorded a time can't correct it (409 independent_lead_required). A
    Completed event from before D-057, which has no times, takes both at once. The status never
    changes; the previous times are kept in the audit entry.
    """
    if event.status not in (Event.Status.IN_PROGRESS, Event.Status.COMPLETED, Event.Status.ABANDONED):
        raise ApiError(
            "transition_not_allowed",
            "Only the times of an event that has started can be corrected.",
            status.HTTP_409_CONFLICT,
            extra={"status": event.status, "allowed_actions": lifecycle.allowed_actions("event", event.status)},
        )
    reason = _reason(reason)
    if actual_start_at is None and actual_end_at is None:
        raise _invalid("actual_start_at", "Give the corrected start, end or both.")
    if actual_end_at is not None and event.status == Event.Status.IN_PROGRESS:
        raise _invalid("actual_end_at", "This event hasn't ended; record its end with complete or abandon.")
    if event.actual_start_at is None and (actual_start_at is None or actual_end_at is None):
        raise _invalid("actual_start_at", "This event has no recorded times yet; give both the start and the end.")

    recorders = []
    if actual_start_at is not None:
        recorders.append(event.actual_start_recorded_by_id)
    if actual_end_at is not None:
        recorders.append(event.actual_end_recorded_by_id)
    if getattr(actor, "pk", None) is not None and actor.pk in recorders:
        raise ApiError(
            "independent_lead_required",
            "A correction needs a second event lead: you recorded this time, so someone else must correct it.",
            status.HTTP_409_CONFLICT,
        )

    now = timezone.now()
    start = _past_instant(actual_start_at, "actual_start_at", now) if actual_start_at is not None else None
    end = _past_instant(actual_end_at, "actual_end_at", now) if actual_end_at is not None else None
    final_start = start or event.actual_start_at
    final_end = end or event.actual_end_at
    if final_end is not None and final_start is not None and final_end < final_start:
        raise _invalid("actual_end_at", "The end must be on or after the start.")
    zone = _input_zone(time_zone, event.time_zone)

    changes: dict[str, Any] = {}
    previous: dict[str, Any] = {}
    if start is not None:
        previous["actual_start_at"] = event.actual_start_at.isoformat() if event.actual_start_at else None
        changes.update(
            actual_start_at=start,
            actual_start_recorded_at=now,
            actual_start_recorded_by=_who(actor),
            actual_start_source=TimeSource.CORRECTION,
            actual_start_zone=zone,
        )
    if end is not None:
        previous["actual_end_at"] = event.actual_end_at.isoformat() if event.actual_end_at else None
        changes.update(
            actual_end_at=end,
            actual_end_recorded_at=now,
            actual_end_recorded_by=_who(actor),
            actual_end_source=TimeSource.CORRECTION,
            actual_end_zone=zone,
        )
    payload: dict[str, Any] = {"actual_start_at": final_start}
    if final_end is not None:
        payload["actual_end_at"] = final_end
    with transaction.atomic():
        return _move_event(
            event,
            action="correct_times",
            version=version,
            changes=changes,
            actor=actor,
            event_type=events.EVENT_TIMES_CORRECTED,
            payload=payload,
            details={"reason": reason, "time_zone": zone, "previous": previous},
        )
