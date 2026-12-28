"""P7.5 part 2: notification preferences (D-059, Doc 04 WF-04G).

Required notices stay on; optional ones follow the person's choice, for future notices only.
"""

from uuid import uuid4

from django.test import override_settings
from django.utils import timezone

from audit.models import AuditEntry
from notifications import services
from notifications.models import EmailDelivery, Notice, NotificationPreference
from notifications.preferences import CATEGORIES
from notifications.rules import RULES
from outbox.services import DeliveredEvent

from .test_notifications import people
from .test_policy_v2 import PolicyTestCase

URL = "/api/v1/me/notification-preferences/"


def change(category: str, channel: str, enabled: bool) -> dict:
    return {"preferences": [{"category": category, "channel": channel, "enabled": enabled}]}


class PreferenceTestCase(PolicyTestCase):
    def put(self, actor: str, body: dict):
        return self.golden.client(actor).put(URL, body, format="json")

    def activated(self) -> Notice | None:
        competition = self.ready.competition
        event = DeliveredEvent(
            id=uuid4(),
            type="competition.activated",
            version=1,
            payload={
                "competition_id": str(competition.public_id),
                "organization_id": str(self.riverside.public_id),
                "start_date": "2027-01-01",
                "end_date": "2027-01-31",
            },
            aggregate_type="competition",
            aggregate_id=str(competition.public_id),
            aggregate_version=None,
            organization_id=self.riverside.public_id,
            occurred_at=timezone.now(),
            request_id="",
        )
        return services.notify(services.rules_for("competition.activated")[0], event)


class CatalogueTests(PreferenceTestCase):
    def test_every_rule_has_a_known_category(self):
        self.assertEqual({rule.category for rule in RULES} - set(CATEGORIES), set())

    def test_the_defaults_show_with_nothing_saved(self):
        response = self.golden.client("coordinator").get(URL)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertFalse(body["email_available"])  # email is off for the platform until the IT gate
        rows = {row["category"]: row for row in body["categories"]}
        self.assertEqual(list(rows), list(CATEGORIES))
        self.assertEqual(rows["team_access"]["in_app"], {"enabled": True, "locked": True, "offered": True})
        self.assertEqual(rows["team_access"]["email"], {"enabled": False, "locked": False, "offered": True})
        self.assertEqual(rows["readiness"]["email"], {"enabled": True, "locked": False, "offered": True})
        self.assertEqual(rows["competition_updates"]["in_app"], {"enabled": True, "locked": False, "offered": True})
        self.assertEqual(rows["competition_updates"]["email"], {"enabled": False, "locked": True, "offered": False})
        self.assertEqual(rows["venue_events"]["email"], {"enabled": True, "locked": True, "offered": True})
        self.assertEqual(rows["team_access"]["name"], "Team & Access")
        self.assertFalse(NotificationPreference.objects.exists())

    def test_preferences_are_the_persons_own_in_any_workspace(self):
        self.assertIn(self.client.get(URL).status_code, {401, 403})
        self.assertEqual(self.golden.client("individual").get(URL).status_code, 200)


class ChangeTests(PreferenceTestCase):
    def test_a_choice_is_saved_audited_once_and_shown(self):
        response = self.put("coordinator", change("team_access", "email", True))
        self.assertEqual(response.status_code, 200, response.content)
        rows = {row["category"]: row for row in response.json()["categories"]}
        self.assertTrue(rows["team_access"]["email"]["enabled"])
        self.assertEqual(self.put("coordinator", change("team_access", "email", True)).status_code, 200)
        entries = AuditEntry.objects.filter(action="notification.preferences_changed")
        self.assertEqual(entries.count(), 1)  # repeating it changed nothing
        self.assertEqual(
            entries.get().details["changes"], [{"category": "team_access", "channel": "email", "enabled": True}]
        )
        # Someone else's choices are untouched.
        other = {r["category"]: r for r in self.golden.client("owner").get(URL).json()["categories"]}
        self.assertFalse(other["team_access"]["email"]["enabled"])

    def test_required_and_unknown_channels_are_refused(self):
        locked = self.put("coordinator", change("team_access", "in_app", False))
        self.assertEqual((locked.status_code, locked.json()["error"]["code"]), (400, "validation_error"))
        self.assertIn("can't be changed", locked.json()["error"]["message"])
        not_offered = self.put("coordinator", change("competition_updates", "email", True))
        self.assertEqual(not_offered.status_code, 400)
        unknown = self.put("coordinator", change("marketing", "email", True))
        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(self.put("coordinator", {"preferences": []}).status_code, 400)
        self.assertFalse(NotificationPreference.objects.exists())


class ApplyTests(PreferenceTestCase):
    def test_switching_competition_updates_off_affects_future_notices_only(self):
        earlier = self.activated()
        assert earlier is not None
        self.assertIn("coordinator", people(earlier))
        self.put("coordinator", change("competition_updates", "in_app", False))
        later = self.activated()
        assert later is not None
        self.assertNotIn("coordinator", people(later))
        self.assertIn("director", people(later))
        self.assertIn("coordinator", people(earlier))  # what was already in the inbox stays
        self.assertFalse(later.recipients.filter(user__isnull=True).exists())  # opting out is not "unreached"

    def test_when_everyone_opts_out_no_notice_is_built(self):
        first = self.activated()
        assert first is not None
        for name in people(first):
            self.put(name, change("competition_updates", "in_app", False))
        self.assertIsNone(self.activated())

    @override_settings(NOTIFICATIONS_EMAIL_ENABLED=True)
    def test_team_access_email_goes_only_to_those_who_opted_in(self):
        self.put("owner", change("team_access", "email", True))
        self.ask("coordinator", ["org_viewer"])
        emailed = set(EmailDelivery.objects.values_list("recipient__user__email", flat=True))
        self.assertEqual(emailed, {"owner@golden.test"})  # second owner and access admin stay in-app only

    @override_settings(NOTIFICATIONS_EMAIL_ENABLED=True)
    def test_readiness_email_is_on_until_switched_off(self):
        self.put("director", change("readiness", "email", False))
        self.submit()
        notice = self.notice("readiness.evidence_submitted")
        self.assertEqual(people(notice), {"director", "reviewer"})  # in-app stays required
        emailed = set(EmailDelivery.objects.values_list("recipient__user__email", flat=True))
        self.assertEqual(emailed, {"reviewer@golden.test"})

    def test_with_platform_email_off_choices_queue_nothing(self):
        self.put("owner", change("team_access", "email", True))
        self.ask("coordinator", ["org_viewer"])
        self.assertFalse(EmailDelivery.objects.exists())
