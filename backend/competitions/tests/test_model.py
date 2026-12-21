"""P5.2: the decided competition model (D-055, D-057, D-058, D-062), service rules and database rules."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.test import TestCase

from access.tests.golden import Golden, build_golden
from audit.models import AuditEntry
from competitions import selectors, services
from competitions.models import Competition, Event, EventParticipation, LinkRequest, Team, VenueRecord
from competitions.tests.test_competitions import immediate_constraints
from organizations.selectors import find_context
from organizations.services import create_organization
from outbox.models import OutboxEvent
from platform_core.errors import ApiError
from readiness.selectors import setup_candidates
from readiness.services import CheckSpec, open_readiness

US: dict[str, Any] = {"country": "US", "time_zone": "America/Los_Angeles"}
START = datetime(2027, 3, 6, 3, 0, tzinfo=UTC)  # 19:00 on 5 March in Los Angeles


def context_of(golden: Golden, actor: str) -> Any:
    organization = golden.organizations[golden.acting[actor] or ""]
    return find_context(golden.users[actor], str(organization.public_id))


def field_of(raised: ApiError) -> str:
    return next(iter(raised.fields or {}))


class CompetitionFieldTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()

    def create(self, **overrides: Any) -> Competition:
        details = {"organization": self.golden.organizations["riverside"], "name": "Spring Cup", "sport": "SOCCER"}
        return services.create_competition(**{**details, **US, **overrides})

    def test_a_draft_keeps_every_decided_field(self):
        """D-055 2.5: name, sport, country and zone; optional subdivision, season, description and dates."""
        cup = self.create(
            country="us",
            subdivision="us-ca",
            season_label=" 2027 Spring ",
            description="Youth soccer across the Bay Area.",
            start_date=date(2027, 3, 1),
            end_date=date(2027, 4, 30),
        )
        cup.refresh_from_db()
        self.assertEqual(
            (cup.status, cup.country_id, cup.subdivision_id, cup.time_zone, cup.season_label),
            ("draft", "US", "US-CA", "America/Los_Angeles", "2027 Spring"),
        )
        self.assertEqual((cup.start_date, cup.end_date), (date(2027, 3, 1), date(2027, 4, 30)))
        entry = AuditEntry.objects.get(action="competition.created", target_id=str(cup.public_id))
        self.assertEqual(entry.details["country"], "US")

    def test_dates_are_optional_in_draft(self):
        cup = self.create()
        self.assertEqual((cup.start_date, cup.end_date, cup.subdivision_id), (None, None, None))

    def test_invalid_fields_are_refused_one_by_one(self):
        cases: dict[str, dict[str, Any]] = {
            "name": {"name": "x" * 121},
            "country": {"country": "UK"},
            "subdivision": {"country": "GB", "subdivision": "US-CA"},
            "time_zone": {"time_zone": "PST"},
            "season_label": {"season_label": "s" * 61},
            "description": {"description": "d" * 1001},
            "end_date": {"start_date": date(2027, 4, 1), "end_date": date(2027, 3, 1)},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field), self.assertRaises(ApiError) as raised:
                self.create(**overrides)
            self.assertEqual(field_of(raised.exception), field)
        self.assertEqual(Competition.objects.count(), 0)

    def test_a_country_need_not_be_enabled_for_a_draft(self):
        """D-055 2.5: being enabled for live use is checked at activation (P5.3), not at creation."""
        self.assertEqual(self.create(country="GB", time_zone="Europe/London").country_id, "GB")

    def test_the_database_keeps_the_decided_rules(self):
        cup = self.create()
        rows: list[dict[str, Any]] = [
            {"status": "active"},  # Active needs both dates (D-055 1.5)
            {"status": "completed", "start_date": date(2027, 3, 1)},
            {"start_date": date(2027, 4, 1), "end_date": date(2027, 3, 1)},
            {"status": "archived"},  # an archived competition keeps its outcome
            {"archived_from": "completed"},  # only an archived one has an outcome
            {"status": "planned"},  # the old state is gone
            {"time_zone": ""},
        ]
        for values in rows:
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Competition.objects.filter(pk=cup.pk).update(**values)
        Competition.objects.filter(pk=cup.pk).update(
            status="archived", archived_from="canceled", start_date=None, end_date=None
        )


class EventVenueAndDateTests(TestCase):
    golden: Golden
    cup: Competition
    record: VenueRecord

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.cup = services.create_competition(
            organization=cls.golden.organizations["riverside"],
            name="Bay Cup",
            sport="SOCCER",
            start_date=date(2027, 3, 1),
            end_date=date(2027, 3, 31),
            **US,
        )
        cls.record = services.create_venue_record(
            organization=cls.golden.organizations["riverside"],
            name="Mission Park Field",
            city="San Francisco",
            country="US",
            subdivision="US-CA",
            time_zone="America/Los_Angeles",
        )

    def schedule(self, **overrides: Any) -> Event:
        details = {
            "competition": self.cup,
            "name": "Opening Round",
            "venue": self.golden.organizations["northfield"],
            "city": "Sacramento",
            "country": "US",
            "time_zone": "America/Los_Angeles",
            "starts_at": START,
            **overrides,
        }
        return services.schedule_event(**details)

    def test_an_event_at_a_venue_record_has_no_venue_organization(self):
        event = self.schedule(venue=None, venue_record=self.record, city="San Francisco")
        self.assertEqual(
            (event.venue_id, event.venue_record_id, event.venue_name), (None, self.record.pk, "Mission Park Field")
        )
        published = OutboxEvent.objects.get(type="event.scheduled", aggregate_id=str(event.public_id))
        self.assertEqual(published.version, 2)
        self.assertEqual(published.payload["venue_record_id"], str(self.record.public_id))
        self.assertNotIn("venue_id", published.payload)

    def test_a_linked_record_hosts_as_its_organization_too(self):
        northfield = self.golden.organizations["northfield"]
        VenueRecord.objects.filter(pk=self.record.pk).update(linked_organization=northfield, linked_at=START)
        self.record.refresh_from_db()
        event = self.schedule(venue=None, venue_record=self.record)
        self.assertEqual((event.venue_id, event.venue_record_id), (northfield.pk, self.record.pk))
        payload = OutboxEvent.objects.get(type="event.scheduled", aggregate_id=str(event.public_id)).payload
        self.assertEqual(
            (payload["venue_id"], payload["venue_record_id"]), (str(northfield.public_id), str(self.record.public_id))
        )

    def test_exactly_one_venue_and_only_the_organizers_own_record(self):
        elsewhere = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        theirs = services.create_venue_record(
            organization=elsewhere, name="Far Field", city="Leeds", country="GB", time_zone="Europe/London"
        )
        cases: list[tuple[dict[str, Any], str]] = [
            ({"venue_record": self.record}, "venue"),  # both
            ({"venue": None}, "venue"),  # neither
            ({"venue": None, "venue_record": theirs}, "venue_record"),
        ]
        for overrides, field in cases:
            with self.subTest(field=field), self.assertRaises(ApiError) as raised:
                self.schedule(**overrides)
            self.assertEqual(field_of(raised.exception), field)

    def test_the_local_day_in_the_competitions_zone_falls_within_its_dates(self):
        """D-055 1.5: 01:00 UTC on 1 March is still 28 February in Los Angeles."""
        self.schedule(name="Last day", starts_at=datetime(2027, 4, 1, 6, 0, tzinfo=UTC))  # 31 March local
        for starts_at in (datetime(2027, 3, 1, 1, 0, tzinfo=UTC), datetime(2027, 4, 1, 8, 0, tzinfo=UTC)):
            with self.subTest(starts_at=starts_at), self.assertRaises(ApiError) as raised:
                self.schedule(name="Outside", starts_at=starts_at)
            self.assertEqual(field_of(raised.exception), "starts_at")

    def test_no_new_events_under_a_closed_competition(self):
        for values in ({"status": "canceled"}, {"status": "archived", "archived_from": "completed"}):
            Competition.objects.filter(pk=self.cup.pk).update(**values)
            self.cup.refresh_from_db()
            with self.subTest(values=values), self.assertRaises(ApiError) as raised:
                self.schedule()
            self.assertEqual(raised.exception.code, "competition_closed")

    def test_a_venue_record_gets_no_readiness_until_it_is_linked(self):
        Competition.objects.filter(pk=self.cup.pk).update(start_date=None, end_date=None)
        self.cup.refresh_from_db()
        event = self.schedule(venue=None, venue_record=self.record, starts_at=datetime.now(UTC) + timedelta(days=5))
        with self.assertRaises(ApiError) as raised:
            open_readiness(event=event, checks=[CheckSpec("Safety certificate")])
        self.assertEqual(raised.exception.code, "venue_not_on_platform")
        context = context_of(self.golden, "director")
        self.assertNotIn(event.pk, setup_candidates(context).values_list("pk", flat=True))

    def test_the_database_keeps_venue_and_actual_time_rules(self):
        event = self.schedule()
        now = START + timedelta(hours=1)
        rows: list[dict[str, Any]] = [
            {"venue": None},  # an event needs a venue
            {"status": "in_progress"},  # started, but no actual start
            {
                "status": "abandoned",
                "actual_start_at": now,
                "actual_start_recorded_at": now,
                "actual_start_source": "event_lead",
            },
            {
                "actual_start_at": now,
                "actual_start_recorded_at": now,
                "actual_start_source": "event_lead",
            },  # still scheduled
            {"status": "in_progress", "actual_start_at": now},  # who and how are missing
            {
                "status": "in_progress",
                "actual_start_at": now,
                "actual_start_recorded_at": now,
                "actual_start_source": "venue",
            },
            {"status": "cancelled"},  # the old spelling is gone
        ]
        for values in rows:
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Event.objects.filter(pk=event.pk).update(**values)
        later = now + timedelta(hours=2)
        Event.objects.filter(pk=event.pk).update(
            status="completed",
            actual_start_at=now,
            actual_start_recorded_at=now,
            actual_start_source="event_lead",
            actual_start_zone="America/Los_Angeles",
            actual_end_at=later,
            actual_end_recorded_at=later,
            actual_end_source="correction",
            actual_end_zone="America/Los_Angeles",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Event.objects.filter(pk=event.pk).update(actual_end_at=now - timedelta(hours=1))


class RecordTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()

    def test_venue_records_are_validated_and_audited(self):
        riverside = self.golden.organizations["riverside"]
        record = services.create_venue_record(
            organization=riverside,
            name=" Mission Park ",
            city="San Francisco",
            country="us",
            time_zone="America/Los_Angeles",
        )
        self.assertEqual((record.name, record.country_id, record.linked_organization_id), ("Mission Park", "US", None))
        self.assertTrue(AuditEntry.objects.filter(action="venue_record.created", target_id=str(record.public_id)))
        cases: list[tuple[dict[str, Any], str]] = [
            ({"organization": self.golden.organizations["northfield"]}, "organization"),
            ({"name": ""}, "name"),
            ({"city": ""}, "city"),
            ({"country": "ZZ"}, "country"),
            ({"subdivision": "GB-LND"}, "subdivision"),
            ({"time_zone": "Mars/Base"}, "time_zone"),
        ]
        for overrides, field in cases:
            details: dict[str, Any] = {
                "organization": riverside,
                "name": "V",
                "city": "C",
                "country": "US",
                "time_zone": "UTC",
            }
            with self.subTest(field=field), self.assertRaises(ApiError) as raised:
                services.create_venue_record(**{**details, **overrides})
            self.assertEqual(field_of(raised.exception), field)

    def test_teams_are_held_by_clubs_or_kept_as_organizer_references(self):
        """D-062: a club holds its teams; an organizer keeps reference teams; no one else holds teams."""
        own = services.create_team(organization=self.golden.organizations["club_a"], name="Club A U18", sport="soccer")
        reference = services.create_team(
            organization=self.golden.organizations["riverside"], name="Bay FC", sport="SOCCER"
        )
        self.assertEqual((own.kind, reference.kind), ("club", "reference"))
        for organization, field in [(self.golden.organizations["northfield"], "organization")]:
            with self.assertRaises(ApiError) as raised:
                services.create_team(organization=organization, name="Venue XI", sport="SOCCER")
            self.assertEqual(field_of(raised.exception), field)
        with self.assertRaises(ApiError) as raised:
            services.create_team(organization=self.golden.organizations["club_a"], name="X", sport="QUIDDITCH")
        self.assertEqual(field_of(raised.exception), "sport")
        # Only a reference team can be linked to a club; a club's own team is already its own.
        with self.assertRaises(IntegrityError), transaction.atomic():
            Team.objects.filter(pk=own.pk).update(
                linked_organization=self.golden.organizations["club_b"], linked_at=START
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Team.objects.filter(pk=reference.pk).update(linked_organization=self.golden.organizations["club_b"])
        context = context_of(self.golden, "director")
        self.assertEqual(list(selectors.teams(context).values_list("name", flat=True)), ["Bay FC"])


class ParticipationAndLinkTableTests(TestCase):
    """The tables P5.4 and P5.5 write to; their database rules are in force now (D-046)."""

    golden: Golden
    cup: Competition
    event: Event
    record: VenueRecord
    team: Team

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        riverside = cls.golden.organizations["riverside"]
        cls.cup = services.create_competition(organization=riverside, name="Link Cup", sport="SOCCER", **US)
        cls.event = services.schedule_event(
            competition=cls.cup,
            name="Final",
            venue=cls.golden.organizations["northfield"],
            city="Sacramento",
            country="US",
            time_zone="America/Los_Angeles",
            starts_at=START,
        )
        cls.record = services.create_venue_record(
            organization=riverside, name="Mission Park", city="San Francisco", country="US", time_zone="UTC"
        )
        cls.team = services.create_team(organization=riverside, name="Bay FC", sport="SOCCER")

    def test_participation_is_one_row_per_organization_with_consistent_answers(self):
        club = self.golden.organizations["club_a"]
        invited = EventParticipation.objects.create(event=self.event, organization=club, invited_at=START)
        self.assertEqual(list(selectors.event_participations(self.event)), [invited])
        with self.assertRaises(IntegrityError), transaction.atomic():
            EventParticipation.objects.create(event=self.event, organization=club, invited_at=START)
        for values in ({"status": "accepted"}, {"status": "revoked"}, {"responded_at": START}, {"status": "maybe"}):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                EventParticipation.objects.filter(pk=invited.pk).update(**values)
        EventParticipation.objects.filter(pk=invited.pk).update(status="accepted", responded_at=START)

    def test_a_link_request_names_one_record_and_keeps_duties_separate(self):
        director, coordinator = self.golden.users["director"], self.golden.users["coordinator"]
        base = {
            "organization": self.golden.organizations["riverside"],
            "candidate": self.golden.organizations["northfield"],
            "proposed_by": coordinator,
            "proposed_at": START,
            "expires_at": START + timedelta(hours=72),
        }
        pending = LinkRequest.objects.create(venue_record=self.record, **base)
        for extra in (
            {},  # a second open proposal for the same record
            {"team": self.team},  # two records
        ):
            with self.subTest(extra=extra), self.assertRaises(IntegrityError), transaction.atomic():
                immediate_constraints()
                LinkRequest.objects.create(venue_record=self.record, **{**base, **extra})
        with self.assertRaises(IntegrityError), transaction.atomic():
            LinkRequest.objects.create(**base)  # no record
        with self.assertRaises(IntegrityError), transaction.atomic():
            LinkRequest.objects.create(team=self.team, **{**base, "expires_at": START})
        for values in (
            {"approved_by": coordinator, "approved_at": START},  # the proposer approves their own proposal
            {"approved_by": director},  # an approval without its time
            {"status": "accepted", "responded_at": START},  # accepted before the organizer approved
            {"status": "declined"},  # declined without an answer time
            {"responded_at": START},  # still pending, yet answered
        ):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                LinkRequest.objects.filter(pk=pending.pk).update(**values)
        LinkRequest.objects.filter(pk=pending.pk).update(
            approved_by=director, approved_at=START, status="accepted", responded_at=START + timedelta(hours=1)
        )
        # Once answered, a new proposal for the same record may be made.
        LinkRequest.objects.create(venue_record=self.record, **base)
