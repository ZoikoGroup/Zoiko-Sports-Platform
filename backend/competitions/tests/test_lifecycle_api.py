"""P5.3: the status moves over HTTP, on the golden event (D-055, D-057, Doc 01 §03).

Each move is its own endpoint: it takes the version the caller saw, needs an Idempotency-Key and
answers with the record as it is now; another organization's record is 404; a role without the
permission is 403.
"""

from datetime import timedelta
from typing import Any
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from access.tests.golden import PASSWORD, Golden, build_golden
from competitions import services
from competitions.models import Competition, Event
from organizations.services import create_organization, grant_membership
from platform_core.timeutils import to_local

ZONE = "America/Los_Angeles"


class LifecycleApiTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        # A second event lead at Riverside: running an event is EVENT_LEAD's (D-057, access migration 0006).
        lead = get_user_model().objects.create_user("lead@golden.test", PASSWORD, full_name="Second Lead")
        grant_membership(user=lead, organization=cls.golden.organizations["riverside"], role="event_lead")
        cls.golden.users["lead"] = lead
        cls.golden.acting["lead"] = "riverside"

    def competition(self, organization: Any = None, **details: Any) -> Competition:
        today = to_local(timezone.now(), ZONE).date()
        options: dict[str, Any] = {
            "sport": "SOCCER",
            "country": "US",
            "time_zone": ZONE,
            "start_date": today - timedelta(days=1),
            "end_date": today + timedelta(days=30),
        }
        options.update(details)
        return services.create_competition(
            organization=organization or self.golden.organizations["riverside"], name="Riverside Cup", **options
        )

    def event(self, competition: Competition, name: str = "Opening Round") -> Event:
        return services.schedule_event(
            competition=competition,
            name=name,
            venue=self.golden.organizations["northfield"],
            city="San Francisco",
            country="US",
            time_zone=ZONE,
            starts_at=timezone.now() + timedelta(days=1),
        )

    def post(self, actor: str, url: str, body: dict[str, Any], key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        return self.golden.client(actor).post(url, body, format="json", headers=headers)

    def move(self, actor: str, competition: Competition, action: str, **body: Any):
        competition.refresh_from_db()
        url = f"/api/v1/competitions/{competition.public_id}/{action}/"
        return self.post(actor, url, {"version": competition.version, **body})

    def run_event(self, actor: str, event: Event, action: str, **body: Any):
        event.refresh_from_db()
        return self.post(actor, f"/api/v1/events/{event.public_id}/{action}/", {"version": event.version, **body})

    def test_a_competition_goes_through_its_whole_lifecycle(self):
        cup = self.competition()
        response = self.move("director", cup, "activate")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual((body["status"], body["version"], body["actions"]), ("active", 2, ["complete", "cancel"]))
        event = self.event(cup)

        started = self.run_event("director", event, "start", time_zone="Europe/London")
        self.assertEqual(started.status_code, 200, started.content)
        self.assertEqual(
            (started.json()["status"], started.json()["actual_start_source"], started.json()["actual_start_zone"]),
            ("in_progress", "event_lead", "Europe/London"),
        )
        self.assertEqual(started.json()["actions"], ["complete", "abandon"])
        ended = self.run_event("lead", event, "complete")
        self.assertEqual((ended.status_code, ended.json()["status"]), (200, "completed"), ended.content)

        completed = self.move("coordinator", cup, "complete")
        self.assertEqual((completed.status_code, completed.json()["status"]), (200, "completed"), completed.content)
        archived = self.move("director", cup, "archive")
        self.assertEqual(
            (archived.json()["status"], archived.json()["archived_from"], archived.json()["actions"]),
            ("archived", "completed", []),
        )

    def test_blocked_and_not_allowed_moves_say_why(self):
        cup = self.competition(start_date=None, end_date=None, sport="CRICKET")
        blocked = self.move("director", cup, "activate")
        self.assertEqual(blocked.status_code, 409, blocked.content)
        error = blocked.json()["error"]
        self.assertEqual(error["code"], "transition_blocked")
        self.assertEqual([r["code"] for r in error["reasons"]], ["sport_not_enabled", "dates_required"])

        not_allowed = self.move("director", cup, "complete")
        self.assertEqual(not_allowed.status_code, 409)
        self.assertEqual(
            (not_allowed.json()["error"]["code"], not_allowed.json()["error"]["allowed_actions"]),
            ("transition_not_allowed", ["activate", "cancel"]),
        )

    def test_a_stale_version_answers_409_with_the_current_one(self):
        cup = self.competition()
        response = self.post("director", f"/api/v1/competitions/{cup.public_id}/activate/", {"version": 5})
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(
            (response.json()["error"]["code"], response.json()["error"]["current_version"]), ("version_conflict", 1)
        )
        missing = self.post("director", f"/api/v1/competitions/{cup.public_id}/activate/", {})
        self.assertEqual(missing.status_code, 400)
        self.assertIn("version", missing.json()["error"]["fields"])

    def test_a_retry_with_the_same_key_moves_once(self):
        cup = self.competition()
        url, key = f"/api/v1/competitions/{cup.public_id}/activate/", str(uuid4())
        first = self.post("director", url, {"version": 1}, key)
        second = self.post("director", url, {"version": 1}, key)
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(second.headers["Idempotent-Replayed"], "true")
        self.assertEqual(Competition.objects.get(pk=cup.pk).version, 2)

    def test_the_cancel_preview_then_the_cancellation(self):
        cup = self.competition()
        self.move("director", cup, "activate")
        first, second = self.event(cup), self.event(cup, "Second Round")
        preview = self.golden.client("director").get(f"/api/v1/competitions/{cup.public_id}/cancel-preview/")
        self.assertEqual(preview.status_code, 200, preview.content)
        impact = preview.json()
        self.assertEqual((impact["can_cancel"], impact["open_events"], impact["finished_events"]), (True, 2, 0))
        self.assertEqual({e["id"] for e in impact["events_to_cancel"]}, {str(first.public_id), str(second.public_id)})

        stale = self.move("director", cup, "cancel", reason="Sponsor withdrew", open_events=1)
        self.assertEqual((stale.status_code, stale.json()["error"]["code"]), (409, "impact_changed"))
        canceled = self.move("director", cup, "cancel", reason="Sponsor withdrew", open_events=2)
        self.assertEqual(canceled.status_code, 200, canceled.content)
        self.assertEqual(
            (canceled.json()["status"], canceled.json()["cancel_reason"]), ("canceled", "Sponsor withdrew")
        )
        self.assertIsNotNone(canceled.json()["canceled_at"])
        self.assertEqual(set(Event.objects.values_list("status", flat=True)), {"canceled"})

    def test_an_event_is_canceled_or_abandoned_with_a_reason(self):
        cup = self.competition()
        self.move("director", cup, "activate")
        planned, running = self.event(cup), self.event(cup, "Second Round")
        canceled = self.run_event("coordinator", planned, "cancel", reason="Pitch flooded")
        self.assertEqual(canceled.status_code, 200, canceled.content)
        self.assertEqual(
            (canceled.json()["status"], canceled.json()["cancel_reason"], canceled.json()["actual_end_at"]),
            ("canceled", "Pitch flooded", None),
        )
        self.run_event("director", running, "start")
        no_reason = self.run_event("director", running, "abandon")
        self.assertIn("reason", no_reason.json()["error"]["fields"])
        abandoned = self.run_event("director", running, "abandon", reason="Thunderstorm")
        self.assertEqual(
            (abandoned.json()["status"], abandoned.json()["abandon_reason"]), ("abandoned", "Thunderstorm")
        )

    def test_a_correction_needs_a_second_event_lead(self):
        cup = self.competition()
        self.move("director", cup, "activate")
        event = self.event(cup)
        start = (timezone.now() - timedelta(minutes=30)).isoformat()
        self.run_event("director", event, "start", at=start)
        earlier = (timezone.now() - timedelta(minutes=40)).isoformat()
        own = self.run_event("director", event, "correct-times", reason="Typo", actual_start_at=earlier)
        self.assertEqual((own.status_code, own.json()["error"]["code"]), (409, "independent_lead_required"))
        other = self.run_event("lead", event, "correct-times", reason="Typo", actual_start_at=earlier)
        self.assertEqual(other.status_code, 200, other.content)
        self.assertEqual((other.json()["status"], other.json()["actual_start_source"]), ("in_progress", "correction"))

    def test_another_organizations_records_are_404_and_other_roles_403(self):
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        theirs = self.competition(organization=other)
        their_event = self.event(theirs)
        self.assertEqual(self.move("director", theirs, "activate").status_code, 404)
        self.assertEqual(
            self.golden.client("director").get(f"/api/v1/competitions/{theirs.public_id}/cancel-preview/").status_code,
            404,
        )
        self.assertEqual(self.run_event("director", their_event, "cancel", reason="R").status_code, 404)

        cup = self.competition()
        event = self.event(cup)
        for actor in ("officials", "access_manager", "venue_staff", "club_c"):
            with self.subTest(actor=actor):
                self.assertEqual(self.move(actor, cup, "activate").status_code, 403)
                self.assertEqual(self.run_event(actor, event, "start").status_code, 403)
        # COMP_MANAGER alone moves statuses but does not run an event on the day (D-057).
        self.assertEqual(self.run_event("coordinator", event, "start").status_code, 403)
        self.assertEqual(Competition.objects.get(pk=cup.pk).status, "draft")

    def test_lists_and_details_show_the_next_actions(self):
        cup = self.competition()
        self.event(cup)
        listed = self.golden.client("director").get("/api/v1/competitions/").json()["results"][0]
        self.assertEqual(
            (listed["actions"], listed["cancel_reason"], listed["canceled_at"]), (["activate", "cancel"], "", None)
        )
        events = self.golden.client("director").get(f"/api/v1/competitions/{cup.public_id}/events/").json()["results"]
        self.assertEqual(events[0]["actions"], ["start", "cancel"])
