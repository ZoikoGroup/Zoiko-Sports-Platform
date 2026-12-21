"""Write operations of the competitions module (the public write interface).

- Only an active organizer organization can own a competition, keep venue records or reference
  teams; a club holds its own teams; only an active venue organization hosts as an organization.
- A competition is created as Draft with a name (1-120 characters), a sport key, a country and an
  IANA time zone; subdivision, season label, description and local dates are optional (D-055 2.5).
- An event is scheduled at a venue organization or at one of the organizer's venue records; its
  country is an ISO 3166-1 code of the reference data and sets its region; when the competition
  has dates, the event's local day (in the competition's zone) must fall within them (D-055 1.5).
- Each operation runs in one transaction with its audit entry (P3) and, where declared, its event
  (P4), so the change, its audit record and its event commit or roll back together.
- Other modules call these functions; they never import this module's models.
"""

from datetime import date, datetime
from typing import Any

from django.db import transaction
from rest_framework import status

from audit.services import record
from outbox.services import publish
from platform_core.errors import ApiError
from platform_core.timeutils import InvalidTimeZoneError, get_time_zone, to_local, to_utc
from reference import selectors as reference

from . import events
from .models import Competition, Event, Team, VenueRecord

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
