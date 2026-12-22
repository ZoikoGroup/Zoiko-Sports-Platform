"""P5.3: lifecycle as data, the status moves and their guards (D-055 1.2-1.5, D-057, Doc 01 §03).

The table allows exactly the decided moves; every command checks the move, the version the caller
saw and its guards, and writes the change, its audit entry and its event together.
"""

from datetime import date, datetime, timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from access.tests.golden import Golden, build_golden
from audit.models import AuditEntry
from competitions import lifecycle, services
from competitions.models import Competition, CompetitionStatus, Event, EventStatus
from outbox.models import OutboxEvent
from platform_core.concurrency import VersionConflict
from platform_core.errors import ApiError
from platform_core.timeutils import to_local

ZONE = "America/Los_Angeles"


def code(error: ApiError) -> str:
    return error.code


def reasons(error: ApiError) -> list[str]:
    return [reason["code"] for reason in (error.extra or {})["reasons"]]


def field(error: ApiError) -> str:
    return next(iter(error.fields or {}))


def extra(error: ApiError) -> dict[str, Any]:
    return error.extra or {}


def known[T: (date, datetime)](value: T | None) -> T:
    """A value the step before has set (narrows the type for the checks below)."""
    assert value is not None
    return value


class TableTests(TestCase):
    def test_the_competition_moves_are_exactly_d055(self):
        C = CompetitionStatus
        self.assertEqual(
            lifecycle.pairs(lifecycle.COMPETITION_TRANSITIONS),
            {
                (C.DRAFT, C.ACTIVE),
                (C.DRAFT, C.CANCELED),
                (C.ACTIVE, C.COMPLETED),
                (C.ACTIVE, C.CANCELED),
                (C.COMPLETED, C.ARCHIVED),
                (C.CANCELED, C.ARCHIVED),
            },
        )

    def test_the_event_moves_are_exactly_d055(self):
        E = EventStatus
        self.assertEqual(
            lifecycle.pairs(lifecycle.EVENT_TRANSITIONS),
            {
                (E.DRAFT, E.SCHEDULED),
                (E.DRAFT, E.CANCELED),
                (E.SCHEDULED, E.IN_PROGRESS),
                (E.SCHEDULED, E.CANCELED),
                (E.IN_PROGRESS, E.COMPLETED),
                (E.IN_PROGRESS, E.ABANDONED),
            },
        )

    def test_the_next_actions_follow_the_table_and_final_states_have_none(self):
        self.assertEqual(lifecycle.allowed_actions("competition", "draft"), ["activate", "cancel"])
        self.assertEqual(lifecycle.allowed_actions("competition", "archived"), [])
        self.assertEqual(lifecycle.allowed_actions("event", "scheduled"), ["start", "cancel"])
        self.assertEqual(lifecycle.allowed_actions("event", "in_progress"), ["complete", "abandon"])
        for final in lifecycle.EVENT_FINAL:
            self.assertEqual(lifecycle.allowed_actions("event", final), [])

    def test_a_move_not_in_the_table_is_refused_with_the_allowed_ones(self):
        with self.assertRaises(ApiError) as raised:
            lifecycle.require("competition", "complete", "draft")
        self.assertEqual((raised.exception.code, raised.exception.status_code), ("transition_not_allowed", 409))
        self.assertEqual(raised.exception.extra, {"status": "draft", "allowed_actions": ["activate", "cancel"]})


class LifecycleTestCase(TestCase):
    golden: Golden
    director: Any
    coordinator: Any

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.director = cls.golden.users["director"]
        cls.coordinator = cls.golden.users["coordinator"]

    def today(self):
        return to_local(timezone.now(), ZONE).date()

    def competition(self, *, dated: bool = True, **details: Any) -> Competition:
        options: dict[str, Any] = {"sport": "SOCCER", "country": "US", "time_zone": ZONE}
        if dated:
            options.update(start_date=self.today() - timedelta(days=2), end_date=self.today() + timedelta(days=30))
        options.update(details)
        return services.create_competition(organization=self.golden.organizations["riverside"], name="Cup", **options)

    def event(self, competition: Competition, name: str = "Round 1", days: float = 1) -> Event:
        return services.schedule_event(
            competition=competition,
            name=name,
            venue=self.golden.organizations["northfield"],
            city="San Francisco",
            country="US",
            time_zone=ZONE,
            starts_at=timezone.now() + timedelta(days=days),
        )

    def active(self, **details: Any) -> Competition:
        competition = self.competition(**details)
        return services.activate_competition(competition=competition, version=competition.version)

    def started(self, competition: Competition | None = None, *, actor: Any = None, ago: int = 60) -> Event:
        event = self.event(competition or self.active())
        return services.start_event(
            event=event, version=event.version, at=timezone.now() - timedelta(minutes=ago), actor=actor
        )

    def raises(self, call: Any, **kwargs: Any) -> ApiError:
        with self.assertRaises(ApiError) as raised:
            call(**kwargs)
        return raised.exception


class CompetitionMoveTests(LifecycleTestCase):
    def test_activation_lists_every_unmet_guard_at_once(self):
        """Doc 01 §03: an enabled sport and market, and both dates (D-055 1.5)."""
        cup = self.competition(dated=False, sport="CRICKET", country="IN", time_zone="Asia/Kolkata")
        error = self.raises(services.activate_competition, competition=cup, version=cup.version)
        self.assertEqual((error.code, error.status_code), ("transition_blocked", 409))
        self.assertEqual(reasons(error), ["sport_not_enabled", "market_not_enabled", "dates_required"])
        cup.refresh_from_db()
        self.assertEqual((cup.status, cup.version), ("draft", 1))

    def test_activation_needs_every_event_within_the_dates(self):
        """An event scheduled while the Draft had no dates must fit the dates set later."""
        cup = self.competition(dated=False)
        self.event(cup, "Far away", days=60)
        canceled = self.event(cup, "Called off", days=90)
        services.cancel_event(event=canceled, version=canceled.version, reason="Pitch unavailable")
        Competition.objects.filter(pk=cup.pk).update(
            start_date=self.today(), end_date=self.today() + timedelta(days=30)
        )
        cup.refresh_from_db()
        error = self.raises(services.activate_competition, competition=cup, version=cup.version)
        self.assertEqual(reasons(error), ["events_outside_dates"])
        self.assertIn("Far away", extra(error)["reasons"][0]["message"])
        self.assertNotIn("Called off", extra(error)["reasons"][0]["message"])

    def test_activation_is_audited_and_published_with_the_dates(self):
        cup = self.competition()
        services.activate_competition(competition=cup, version=1, actor=self.director)
        cup.refresh_from_db()
        self.assertEqual((cup.status, cup.version), ("active", 2))
        entry = AuditEntry.objects.get(action="competition.activated", target_id=str(cup.public_id))
        self.assertEqual((entry.before_version, entry.after_version), (1, 2))
        self.assertEqual((entry.details["from"], entry.details["to"]), ("draft", "active"))
        published = OutboxEvent.objects.get(type="competition.activated")
        self.assertEqual(published.payload["start_date"], known(cup.start_date).isoformat())
        self.assertEqual(published.aggregate_version, 2)

    def test_a_stale_version_is_refused_and_nothing_is_written(self):
        cup = self.competition()
        with self.assertRaises(VersionConflict):
            services.activate_competition(competition=cup, version=7)
        self.assertFalse(AuditEntry.objects.filter(action="competition.activated").exists())
        self.assertFalse(OutboxEvent.objects.filter(type="competition.activated").exists())

    def test_completion_waits_for_every_event_to_finish(self):
        cup = self.active()
        running = self.started(cup)
        self.event(cup, "Final")
        error = self.raises(services.complete_competition, competition=cup, version=cup.version)
        self.assertEqual(reasons(error), ["events_not_finished"])
        self.assertIn("2 events", extra(error)["reasons"][0]["message"])

        services.complete_event(event=running, version=running.version)
        final = Event.objects.get(name="Final")
        services.cancel_event(event=final, version=final.version, reason="Rain")
        cup.refresh_from_db()
        services.complete_competition(competition=cup, version=cup.version)
        self.assertEqual(Competition.objects.get(pk=cup.pk).status, "completed")
        self.assertTrue(OutboxEvent.objects.filter(type="competition.completed").exists())

    def test_a_draft_cannot_be_completed(self):
        cup = self.competition()
        error = self.raises(services.complete_competition, competition=cup, version=cup.version)
        self.assertEqual(error.code, "transition_not_allowed")

    def test_cancellation_cancels_each_open_event_on_its_own_record(self):
        """Doc 14 §02: the parent never rewrites its children silently; finished events stay as they are."""
        cup = self.active()
        done = self.started(cup)
        services.complete_event(event=done, version=done.version)
        first, second = self.event(cup, "Round 2"), self.event(cup, "Round 3")
        cup.refresh_from_db()
        services.cancel_competition(
            competition=cup, version=cup.version, reason=" Sponsor withdrew ", open_events=2, actor=self.director
        )
        cup.refresh_from_db()
        self.assertEqual(
            (cup.status, cup.cancel_reason, cup.canceled_by), ("canceled", "Sponsor withdrew", self.director)
        )
        self.assertIsNotNone(cup.canceled_at)
        for event in (first, second):
            event.refresh_from_db()
            self.assertEqual(
                (event.status, event.cancel_reason, event.canceled_at),
                ("canceled", "Sponsor withdrew", cup.canceled_at),
            )
            self.assertEqual(event.version, 2)
            self.assertTrue(AuditEntry.objects.filter(action="event.canceled", target_id=str(event.public_id)).exists())
        causes = OutboxEvent.objects.filter(type="event.canceled").values_list("payload__cause", flat=True)
        self.assertEqual(list(causes), ["competition_canceled", "competition_canceled"])
        self.assertEqual(OutboxEvent.objects.get(type="competition.canceled").payload["canceled_events"], 2)
        done.refresh_from_db()
        self.assertEqual(done.status, "completed")

    def test_cancellation_needs_a_reason_the_current_impact_and_no_event_in_progress(self):
        cup = self.active()
        self.event(cup)
        error = self.raises(
            services.cancel_competition, competition=cup, version=cup.version, reason=" ", open_events=1
        )
        self.assertEqual(field(error), "reason")
        error = self.raises(
            services.cancel_competition, competition=cup, version=cup.version, reason="R", open_events=0
        )
        self.assertEqual((error.code, error.extra), ("impact_changed", {"open_events": 1}))
        self.started(cup)
        error = self.raises(
            services.cancel_competition, competition=cup, version=cup.version, reason="R", open_events=1
        )
        self.assertEqual(reasons(error), ["event_in_progress"])
        self.assertEqual(Competition.objects.get(pk=cup.pk).status, "active")

    def test_archiving_keeps_the_outcome(self):
        draft = self.competition()
        error = self.raises(services.archive_competition, competition=draft, version=draft.version)
        self.assertEqual(error.code, "transition_not_allowed")
        services.cancel_competition(competition=draft, version=draft.version, reason="No venue", open_events=0)
        draft.refresh_from_db()
        services.archive_competition(competition=draft, version=draft.version)
        draft.refresh_from_db()
        self.assertEqual((draft.status, draft.archived_from, draft.cancel_reason), ("archived", "canceled", "No venue"))
        self.assertEqual(OutboxEvent.objects.get(type="competition.archived").payload["outcome"], "canceled")


class EventMoveTests(LifecycleTestCase):
    def test_an_event_starts_only_in_an_active_competition_and_never_in_the_future(self):
        draft_cup = self.competition()
        event = self.event(draft_cup)
        error = self.raises(services.start_event, event=event, version=event.version)
        self.assertEqual(reasons(error), ["competition_not_active"])

        event = self.event(self.active())
        error = self.raises(
            services.start_event, event=event, version=event.version, at=timezone.now() + timedelta(minutes=5)
        )
        self.assertEqual(field(error), "at")
        error = self.raises(services.start_event, event=event, version=event.version, time_zone="Mars/Base")
        self.assertEqual(field(error), "time_zone")

    def test_the_event_lead_records_the_start_with_who_how_and_the_zone(self):
        """D-057: UTC instant, input zone, recorded time, actor and source."""
        event = self.event(self.active())
        at = timezone.now() - timedelta(minutes=10)
        services.start_event(event=event, version=event.version, at=at, time_zone="Europe/London", actor=self.director)
        event.refresh_from_db()
        self.assertEqual((event.status, event.actual_start_at, event.version), ("in_progress", at, 2))
        self.assertEqual(
            (event.actual_start_recorded_by, event.actual_start_source, event.actual_start_zone),
            (self.director, "event_lead", "Europe/London"),
        )
        self.assertIsNotNone(event.actual_start_recorded_at)
        published = OutboxEvent.objects.get(type="event.started").payload["actual_start_at"]
        self.assertTrue(published.startswith(at.strftime("%Y-%m-%dT%H:%M:%S")), published)

    def test_a_time_within_a_minute_of_clock_skew_is_taken_as_now(self):
        event = self.event(self.active())
        services.start_event(event=event, version=event.version, at=timezone.now() + timedelta(seconds=30))
        event.refresh_from_db()
        self.assertLessEqual(known(event.actual_start_at), timezone.now())
        self.assertEqual(event.actual_start_zone, ZONE)

    def test_the_end_is_on_or_after_the_start_and_not_in_the_future(self):
        event = self.started(ago=30)
        before = known(event.actual_start_at) - timedelta(minutes=1)
        self.assertEqual(
            field(self.raises(services.complete_event, event=event, version=event.version, at=before)), "at"
        )
        later = timezone.now() + timedelta(hours=1)
        self.assertEqual(
            field(self.raises(services.complete_event, event=event, version=event.version, at=later)), "at"
        )
        services.complete_event(event=event, version=event.version, actor=self.director)
        event.refresh_from_db()
        self.assertEqual(
            (event.status, event.actual_end_source, event.actual_end_zone), ("completed", "event_lead", ZONE)
        )
        payload = OutboxEvent.objects.get(type="event.completed").payload
        self.assertEqual(
            set(payload), {"event_id", "competition_id", "organization_id", "actual_start_at", "actual_end_at"}
        )

    def test_abandoning_needs_a_reason(self):
        event = self.started()
        self.assertEqual(
            field(self.raises(services.abandon_event, event=event, version=event.version, reason="")), "reason"
        )
        services.abandon_event(event=event, version=event.version, reason="Thunderstorm")
        event.refresh_from_db()
        self.assertEqual((event.status, event.abandon_reason), ("abandoned", "Thunderstorm"))
        self.assertIsNotNone(event.actual_end_at)
        self.assertNotIn("reason", OutboxEvent.objects.get(type="event.abandoned").payload)

    def test_cancel_is_before_the_start_only_and_never_writes_an_end(self):
        event = self.event(self.active())
        future = timezone.now() + timedelta(days=1)
        error = self.raises(services.cancel_event, event=event, version=event.version, reason="R", effective_at=future)
        self.assertEqual(field(error), "effective_at")
        services.cancel_event(event=event, version=event.version, reason="Venue flooded", actor=self.coordinator)
        event.refresh_from_db()
        self.assertEqual(
            (event.status, event.cancel_reason, event.canceled_by), ("canceled", "Venue flooded", self.coordinator)
        )
        self.assertIsNone(event.actual_end_at)

        running = self.started()
        error = self.raises(services.cancel_event, event=running, version=running.version, reason="R")
        self.assertEqual(
            (error.code, extra(error)["allowed_actions"]), ("transition_not_allowed", ["complete", "abandon"])
        )

    def test_a_draft_event_is_scheduled_within_the_dates_unless_the_competition_closed(self):
        cup = self.active()
        event = self.event(cup)
        Event.objects.filter(pk=event.pk).update(status="draft")
        event.refresh_from_db()
        services.schedule_draft_event(event=event, version=event.version, actor=self.director)
        event.refresh_from_db()
        self.assertEqual(event.status, "scheduled")
        self.assertEqual(OutboxEvent.objects.filter(type="event.scheduled").count(), 2)

        Event.objects.filter(pk=event.pk).update(status="draft")
        Competition.objects.filter(pk=cup.pk).update(status="completed")
        event = Event.objects.select_related("competition").get(pk=event.pk)
        error = self.raises(services.schedule_draft_event, event=event, version=event.version)
        self.assertEqual(error.code, "competition_closed")


class CorrectionTests(LifecycleTestCase):
    def test_the_person_who_recorded_a_time_cannot_correct_it(self):
        """D-057: a correction needs a second, independent event lead."""
        event = self.started(actor=self.director)
        earlier = known(event.actual_start_at) - timedelta(minutes=5)
        error = self.raises(
            services.correct_event_times,
            event=event,
            version=event.version,
            reason="Typo",
            actual_start_at=earlier,
            actor=self.director,
        )
        self.assertEqual((error.code, error.status_code), ("independent_lead_required", 409))

    def test_a_second_lead_corrects_and_the_previous_time_stays_in_the_audit_trail(self):
        event = self.started(actor=self.director)
        services.complete_event(event=event, version=event.version, actor=self.director)
        first_start = known(event.actual_start_at)
        earlier = first_start - timedelta(minutes=5)
        services.correct_event_times(
            event=event,
            version=event.version,
            reason="Kick-off was earlier",
            actual_start_at=earlier,
            actor=self.coordinator,
        )
        event.refresh_from_db()
        self.assertEqual(
            (event.status, event.actual_start_at, event.actual_start_source), ("completed", earlier, "correction")
        )
        self.assertEqual((event.actual_start_recorded_by, event.actual_end_source), (self.coordinator, "event_lead"))
        entry = AuditEntry.objects.get(action="event.times_corrected")
        self.assertEqual(entry.details["previous"], {"actual_start_at": first_start.isoformat()})
        self.assertEqual(entry.details["reason"], "Kick-off was earlier")

    def test_corrections_keep_the_time_rules(self):
        running = self.started(actor=self.director, ago=30)
        now = timezone.now()
        cases = [
            ({"actual_end_at": now}, "actual_end_at"),  # it hasn't ended
            ({"actual_start_at": now + timedelta(hours=1)}, "actual_start_at"),  # future
            ({}, "actual_start_at"),  # nothing to correct
        ]
        for change, expected in cases:
            with self.subTest(change=change):
                error = self.raises(
                    services.correct_event_times,
                    event=running,
                    version=running.version,
                    reason="Fix",
                    actor=self.coordinator,
                    **change,
                )
                self.assertEqual(field(error), expected)
        services.complete_event(event=running, version=running.version)
        error = self.raises(
            services.correct_event_times,
            event=running,
            version=running.version,
            reason="Fix",
            actual_end_at=known(running.actual_start_at) - timedelta(minutes=1),
            actor=self.coordinator,
        )
        self.assertEqual(field(error), "actual_end_at")
        scheduled = self.event(self.active())
        error = self.raises(
            services.correct_event_times,
            event=scheduled,
            version=scheduled.version,
            reason="Fix",
            actual_start_at=now,
            actor=self.coordinator,
        )
        self.assertEqual(error.code, "transition_not_allowed")

    def test_a_completed_event_from_before_d057_takes_both_times(self):
        event = self.event(self.active())
        Event.objects.filter(pk=event.pk).update(status="completed")
        event.refresh_from_db()
        start = timezone.now() - timedelta(hours=3)
        error = self.raises(
            services.correct_event_times,
            event=event,
            version=event.version,
            reason="Backfill",
            actual_start_at=start,
            actor=self.coordinator,
        )
        self.assertEqual(field(error), "actual_start_at")
        services.correct_event_times(
            event=event,
            version=event.version,
            reason="Backfill",
            actual_start_at=start,
            actual_end_at=start + timedelta(hours=2),
            actor=self.coordinator,
        )
        event.refresh_from_db()
        self.assertEqual((event.actual_start_source, event.actual_end_source), ("correction", "correction"))


class LifecycleRuleTests(LifecycleTestCase):
    """The database refuses what the services never write (D-046)."""

    def refused(self, model: Any, pk: int, **changes: Any) -> None:
        label = {key: str(value) for key, value in changes.items()}
        with self.subTest(**label), self.assertRaises(IntegrityError), transaction.atomic():
            model.objects.filter(pk=pk).update(**changes)

    def test_reasons_times_and_zones_match_the_status(self):
        cup = self.active()
        event = self.event(cup)
        now = timezone.now()
        self.refused(Competition, cup.pk, canceled_at=now, cancel_reason="R")  # Active, not canceled
        self.refused(Competition, cup.pk, status="canceled", canceled_at=now)  # no reason
        self.refused(Event, event.pk, canceled_at=now, cancel_reason="R")  # Scheduled, not canceled
        self.refused(Event, event.pk, abandon_reason="R")  # not abandoned
        self.refused(
            Event,
            event.pk,
            status="in_progress",
            actual_start_at=now,
            actual_start_recorded_at=now,
            actual_start_source="event_lead",
        )  # no input zone
        running = self.started(cup)
        self.refused(
            Event,
            running.pk,
            status="abandoned",
            actual_end_at=now,
            actual_end_recorded_at=now,
            actual_end_source="event_lead",
            actual_end_zone=ZONE,
        )  # abandoned without a reason

    def test_a_cancellation_from_before_p53_needs_no_reason(self):
        cup = self.competition()
        Competition.objects.filter(pk=cup.pk).update(status="canceled")
        Competition.objects.filter(pk=cup.pk).update(status="archived", archived_from="canceled")
        self.assertEqual(Competition.objects.get(pk=cup.pk).status, "archived")
