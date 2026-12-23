"""P7.1 to P7.4: notices from events, the inbox, acknowledgments, the bell and email copies.

Built on the golden event: Riverside Invitational (organizer; director and coordinator
hold readiness.review) and Northfield Arena (venue; venue_staff holds readiness.submit
and readiness.venue_view). Doc 04's acceptance tests are named where they apply (N01 to N10).
"""

from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from access.tests.golden import Golden, build_golden
from audit.models import AuditEntry
from notifications import email, services
from notifications.models import Acknowledgment, EmailDelivery, Notice, Recipient
from notifications.rules import POLICY_VERSION
from organizations import services as org_services
from organizations.models import Membership
from outbox.models import OutboxEvent
from outbox.services import DeliveredEvent, replay
from outbox.worker import Worker, deliver_due
from platform_core import jobs
from readiness import services as readiness
from readiness.models import ReadinessCheck, UpdateRequest
from readiness.tests.fixtures import PRIVATE, SHARED, GoldenReadiness, build_golden_readiness, schedule
from readiness.tests.test_readiness import contexts

LIST = "/api/v1/me/notifications/"
BADGES = "/api/v1/me/badges/"
MESSAGE = "Private message: upload the renewed certificate by Friday."
NOTE = "Private note: the certificate on file expired."


# Everyone at Northfield whose roles cover the venue's readiness work (venue lead and contributor).
VENUE_PEOPLE = {"venue_lead", "venue_staff"}


def people(notice: Notice) -> set[str]:
    return {r.user.email.split("@")[0] for r in notice.recipients.select_related("user") if r.user}


class NotificationTestCase(TestCase):
    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def setUp(self):
        deliver_due()
        Notice.objects.all().delete()

    def submit(self, title: str = SHARED[1]) -> ReadinessCheck:
        check = self.ready.check(title)
        readiness.submit_evidence(check, title="Evidence")
        deliver_due()
        return check

    def send_back(self, check: ReadinessCheck) -> None:
        readiness.review_check(check, accepted=False, note=NOTE)
        deliver_due()

    def request_update(self) -> UpdateRequest:
        update = readiness.request_update(
            self.ready.readiness,
            message=MESSAGE,
            actor=self.golden.users["director"],
            context=contexts(self.golden)["director"],
        )
        deliver_due()
        return update

    def notice(self, rule: str) -> Notice:
        return Notice.objects.get(rule=rule, state="active")

    def synthetic(self, update: UpdateRequest, *, occurred_at=None) -> DeliveredEvent:
        """Another delivery about the same request (a new revision, as a future "request changed" event will be)."""
        record = self.ready.readiness
        return DeliveredEvent(
            id=uuid4(),
            type="readiness.update_requested",
            version=1,
            payload={
                "request_id": str(update.public_id),
                "readiness_id": str(record.public_id),
                "event_id": str(record.event.public_id),
                "venue_id": str(record.venue.public_id),
                "organizer_id": str(record.event.competition.organization.public_id),
            },
            aggregate_type="readiness",
            aggregate_id=str(record.public_id),
            aggregate_version=None,
            organization_id=record.venue.public_id,
            occurred_at=occurred_at or timezone.now(),
            request_id="",
        )

    def resend(self, update: UpdateRequest) -> None:
        services.notify(services.rules_for("readiness.update_requested")[0], self.synthetic(update))


class EngineTests(NotificationTestCase):
    """P7.1: events become notices for the people whose role covers the work."""

    def test_shared_evidence_tells_the_organizers_reviewers_only(self):
        self.submit()
        notice = self.notice("readiness.evidence_submitted")
        self.assertEqual(people(notice), {"director", "reviewer"})  # READINESS_REVIEWER holders (D-058)
        self.assertEqual(str(notice.organization_id), str(self.golden.organizations["riverside"].public_id))
        self.assertEqual(notice.title, f"Evidence submitted: {SHARED[1]}")
        self.assertEqual(notice.body, "Northfield Arena submitted evidence for Opening Round. Review it.")
        self.assertEqual((notice.priority, notice.revision, notice.policy_version), ("normal", 1, POLICY_VERSION))
        self.assertEqual((notice.target_type, notice.target_id), ("readiness", str(self.ready.readiness.public_id)))
        self.assertFalse(Acknowledgment.objects.exists())  # no acknowledgment asked

    def test_private_checks_and_accepted_reviews_tell_nobody(self):
        readiness.submit_evidence(self.ready.check(PRIVATE[1]), title="Contracts")
        check = self.submit()
        readiness.review_check(check, accepted=True)
        deliver_due()
        self.assertEqual(list(Notice.objects.values_list("rule", flat=True)), ["readiness.evidence_submitted"])

    def test_changes_requested_tells_the_venue_without_the_note(self):
        self.send_back(self.submit())
        notice = self.notice("readiness.changes_requested")
        self.assertEqual(people(notice), VENUE_PEOPLE)
        self.assertEqual(notice.title, f"Changes requested: {SHARED[1]}")
        self.assertNotIn("expired", notice.body)  # Doc 04 §07: no private notes (N10)

    def test_an_update_request_asks_the_venue_for_a_receipt_without_its_message(self):
        self.request_update()
        notice = self.notice("readiness.update_requested")
        self.assertEqual(people(notice), VENUE_PEOPLE)
        self.assertTrue(notice.requires_acknowledgment)
        self.assertEqual(notice.title, "Update requested for Opening Round")
        self.assertNotIn("Friday", notice.title + notice.body)
        ack = Acknowledgment.objects.get(recipient__user=self.golden.users["venue_staff"])
        self.assertEqual(
            (ack.state, ack.revision, ack.policy_version, ack.due_at), ("pending", 1, POLICY_VERSION, None)
        )

    def test_n01_a_replayed_event_never_makes_a_second_notice(self):
        self.request_update()
        event = OutboxEvent.objects.get(type="readiness.update_requested")
        self.assertEqual(replay(include_done=True, consumer=services.CONSUMER, event_id=event.event_id), 1)
        deliver_due()
        self.assertEqual(Notice.objects.count(), 1)
        self.assertEqual(Recipient.objects.count(), len(VENUE_PEOPLE))
        self.assertEqual(Acknowledgment.objects.count(), len(VENUE_PEOPLE))

    def test_nobody_to_tell_is_kept_as_an_unreached_row(self):
        from organizations.services import ensure_organization

        lonely = ensure_organization(name="Quiet Fields", kind="venue", jurisdiction="US")
        _, event = schedule(self.golden, name="Friendly", venue=lonely)
        record, _ = readiness.open_readiness(event=event, checks=[readiness.CheckSpec("Floodlights")])
        readiness.request_update(
            record, message="Anything", actor=self.golden.users["director"], context=contexts(self.golden)["director"]
        )
        deliver_due()
        [row] = Recipient.objects.filter(notice__rule="readiness.update_requested")
        self.assertIsNone(row.user)
        self.assertFalse(Acknowledgment.objects.exists())
        from notifications.selectors import unreached

        self.assertEqual(unreached(lonely.public_id).count(), 1)

    def test_n04_a_resubmission_supersedes_the_earlier_notice(self):
        check = self.submit()
        self.send_back(check)
        readiness.submit_evidence(check, title="Renewed certificate")
        deliver_due()
        first, second = Notice.objects.filter(rule="readiness.evidence_submitted").order_by("revision")
        self.assertEqual((first.state, first.revision), ("superseded", 1))
        self.assertEqual((second.state, second.revision), ("active", 2))

    def test_an_event_processed_late_never_replaces_a_newer_notice(self):
        update = self.request_update()
        event = self.synthetic(update, occurred_at=timezone.now() - timedelta(days=1))
        late = services.notify(services.rules_for("readiness.update_requested")[0], event)
        assert late is not None
        self.assertEqual((late.state, late.revision), ("superseded", 2))
        self.assertEqual(self.notice("readiness.update_requested").revision, 1)


class InboxApiTests(NotificationTestCase):
    """P7.3: the inbox, read state, the watermark and the bell."""

    def test_the_list_shows_your_notices_newest_first_and_never_marks_them_read(self):
        self.submit(SHARED[1])
        self.submit(SHARED[2])
        client = self.golden.client("director")
        data = client.get(LIST).json()
        self.assertEqual([n["title"] for n in data["results"]], [f"Evidence submitted: {t}" for t in SHARED[2:0:-1]])
        item = data["results"][0]
        self.assertEqual(item["kind"], "readiness.evidence_submitted")
        self.assertEqual((item["read"], item["state"], item["acknowledgment"]), (False, "active", None))
        self.assertEqual(item["target"], {"type": "readiness", "id": str(self.ready.readiness.public_id)})
        self.assertEqual(client.get(BADGES).json()["notifications"], {"unread": 2, "needs_acknowledgment": 0})

    def test_read_unread_and_the_views(self):
        self.submit()
        client = self.golden.client("reviewer")
        item = client.get(LIST).json()["results"][0]
        detail = client.get(f"{LIST}{item['id']}/").json()
        self.assertFalse(detail["read"])  # opening the detail read alone changes nothing
        read = client.post(f"{LIST}{item['id']}/read/").json()
        self.assertTrue(read["read"])
        self.assertEqual(client.get(LIST, {"view": "unread"}).json()["results"], [])
        self.assertEqual(client.post(f"{LIST}{item['id']}/unread/").json()["read"], False)
        self.assertEqual(len(client.get(LIST, {"view": "unread"}).json()["results"]), 1)
        self.assertEqual(client.get(LIST, {"view": "later"}).status_code, 400)
        # The director's copy is separate.
        self.assertEqual(self.golden.client("director").get(BADGES).json()["notifications"]["unread"], 1)

    def test_n07_mark_all_read_stops_at_the_watermark(self):
        self.submit(SHARED[1])
        client = self.golden.client("director")
        as_of = client.get(BADGES).json()["as_of"]
        self.submit(SHARED[2])  # arrives after the person looked
        response = client.post(f"{LIST}read-all/", {"as_of": as_of}, format="json")
        self.assertEqual(response.json()["updated"], 1)
        [unread] = client.get(LIST, {"view": "unread"}).json()["results"]
        self.assertEqual(unread["title"], f"Evidence submitted: {SHARED[2]}")
        self.assertEqual(client.post(f"{LIST}read-all/", {}, format="json").json()["updated"], 1)
        self.assertEqual(client.get(BADGES).json()["notifications"]["unread"], 0)

    def test_badges_answer_304_while_nothing_changed(self):
        client = self.golden.client("director")
        first = client.get(BADGES)
        self.assertEqual(first.json()["notifications"], {"unread": 0, "needs_acknowledgment": 0})
        etag = first["ETag"]
        unchanged = client.get(BADGES, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual((unchanged.status_code, unchanged.content), (304, b""))
        self.submit()
        changed = client.get(BADGES, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual((changed.status_code, changed.json()["notifications"]["unread"]), (200, 1))

    def test_the_individual_workspace_has_none(self):
        self.submit()
        data = self.golden.client("individual").get(BADGES).json()
        self.assertEqual(data["notifications"], {"unread": 0, "needs_acknowledgment": 0})


class ScopeTests(NotificationTestCase):
    """N02: nobody else can list, count, open or acknowledge a notice."""

    def test_other_people_and_workspaces_see_nothing(self):
        self.submit()
        item = self.golden.client("director").get(LIST).json()["results"][0]
        for actor in ("officials", "access_manager", "venue_staff", "club_c", "individual"):
            with self.subTest(actor=actor):
                client = self.golden.client(actor)
                self.assertEqual(client.get(LIST).json()["results"], [])
                self.assertEqual(client.get(BADGES).json()["notifications"]["unread"], 0)
                self.assertEqual(client.get(f"{LIST}{item['id']}/").status_code, 404)
                self.assertEqual(client.post(f"{LIST}{item['id']}/read/").status_code, 404)
                response = client.post(
                    f"{LIST}{item['id']}/acknowledge/",
                    {"revision": 1},
                    format="json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                )
                self.assertEqual(response.status_code, 404)
        self.assertEqual(self.golden.client("anonymous").get(BADGES).status_code, 401)

    def test_a_role_change_hides_notices_the_new_role_does_not_cover(self):
        self.submit()
        director = self.golden.users["director"]
        riverside = self.golden.organizations["riverside"]
        membership = Membership.objects.get(user=director, organization=riverside)
        org_services.change_member_role(
            organization=riverside,
            membership_id=membership.public_id,
            role="event_participant",
            version=membership.version,
            # The director holds privileged roles: only an owner may take them away (D-058).
            actor=self.golden.users["owner"],
        )
        deliver_due()
        client = self.golden.client("director")
        self.assertEqual(client.get(LIST).json()["results"], [])
        self.assertEqual(client.get(BADGES).json()["notifications"]["unread"], 0)

    def test_losing_access_revokes_a_pending_acknowledgment(self):
        self.request_update()
        org_services.set_membership_status(
            user=self.golden.users["venue_staff"],
            organization=self.golden.organizations["northfield"],
            status_value="suspended",
        )
        deliver_due()
        ack = Acknowledgment.objects.get(recipient__user=self.golden.users["venue_staff"])
        self.assertEqual((ack.state, ack.reason), ("revoked", services.ACCESS_REASON))


class AcknowledgmentTests(NotificationTestCase):
    """P7.4: explicit acknowledgment, bound to the exact revision (N03, N04, N09, N10)."""

    def ack(self, client, item_id: str, revision: int, key: str | None = None):
        return client.post(
            f"{LIST}{item_id}/acknowledge/",
            {"revision": revision},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
        )

    def test_n03_reading_is_not_acknowledging_and_a_repeat_returns_the_same_receipt(self):
        update = self.request_update()
        client = self.golden.client("venue_staff")
        self.assertEqual(client.get(BADGES).json()["notifications"], {"unread": 1, "needs_acknowledgment": 1})
        [item] = client.get(LIST, {"view": "acknowledgment"}).json()["results"]
        client.post(f"{LIST}{item['id']}/read/")
        client.post(f"{LIST}read-all/", {}, format="json")
        self.assertEqual(client.get(BADGES).json()["notifications"], {"unread": 0, "needs_acknowledgment": 1})
        checks_before = list(self.ready.readiness.checks.values_list("public_id", "state", "reviewed_at"))

        receipt = self.ack(client, item["id"], 1).json()
        self.assertEqual(
            (receipt["revision"], receipt["role"], receipt["policy_version"]), (1, "venue_contributor", POLICY_VERSION)
        )
        again = self.ack(client, item["id"], 1).json()  # a new key: a real second confirmation
        self.assertEqual(again["receipt_id"], receipt["receipt_id"])
        self.assertEqual(client.get(BADGES).json()["notifications"]["needs_acknowledgment"], 0)
        detail = client.get(f"{LIST}{item['id']}/").json()
        self.assertEqual(detail["acknowledgment"]["state"], "acknowledged")
        self.assertEqual(detail["acknowledgment"]["receipt_id"], receipt["receipt_id"])

        # N09: acknowledging never changes the request or the checks.
        update.refresh_from_db()
        self.assertEqual(update.message, MESSAGE)
        self.assertEqual(
            list(self.ready.readiness.checks.values_list("public_id", "state", "reviewed_at")), checks_before
        )
        self.assertEqual(UpdateRequest.objects.count(), 1)
        # N10: the receipt is audited, without the request's message.
        entry = AuditEntry.objects.get(action="notification.acknowledged")
        self.assertEqual(entry.details["receipt"], receipt["receipt_id"])
        self.assertNotIn("Friday", str(entry.details))

    def test_n04_a_newer_revision_closes_the_older_obligation_and_keeps_old_receipts(self):
        update = self.request_update()
        client = self.golden.client("venue_staff")
        [first] = client.get(LIST).json()["results"]
        self.resend(update)

        response = self.ack(client, first["id"], 1)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "notice_superseded"))
        newest = client.get(LIST, {"view": "acknowledgment"}).json()["results"][0]
        self.assertEqual(newest["revision"], 2)
        stale = self.ack(client, newest["id"], 1)
        self.assertEqual((stale.status_code, stale.json()["error"]["code"]), (409, "revision_mismatch"))
        self.assertEqual(self.ack(client, newest["id"], 2).status_code, 200)

        # A receipt given before a newer revision arrives stays as it was.
        self.resend(update)
        states = list(
            Acknowledgment.objects.filter(recipient__user=self.golden.users["venue_staff"])
            .order_by("recipient__notice__revision")
            .values_list("state", flat=True)
        )
        self.assertEqual(states, ["superseded", "acknowledged", "pending"])

    def test_a_notice_without_an_acknowledgment_and_a_missing_key(self):
        self.submit()
        client = self.golden.client("director")
        [item] = client.get(LIST).json()["results"]
        response = self.ack(client, item["id"], 1)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "acknowledgment_not_required"))
        missing = client.post(f"{LIST}{item['id']}/acknowledge/", {"revision": 1}, format="json")
        self.assertIn(missing.status_code, (400, 428))
        bad = self.ack(client, item["id"], 0)
        self.assertEqual(bad.status_code, 400)

    def test_a_revoked_acknowledgment_is_closed(self):
        self.request_update()
        client = self.golden.client("venue_staff")
        [item] = client.get(LIST).json()["results"]
        Acknowledgment.objects.update(state="revoked", reason=services.ACCESS_REASON)
        response = self.ack(client, item["id"], 1)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "acknowledgment_closed"))


@override_settings(NOTIFICATIONS_EMAIL_ENABLED=True)
class EmailTests(NotificationTestCase):
    """P7.2: email copies (N05): re-checked before sending, retried, never sent twice."""

    def test_each_person_gets_one_email_without_private_text(self):
        self.request_update()
        self.assertEqual(email.send_due(), len(VENUE_PEOPLE))
        self.assertEqual(email.send_due(), 0)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), sorted(f"{p}@golden.test" for p in VENUE_PEOPLE))
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Zoiko Sports: Update requested for Opening Round")
        self.assertNotIn("Friday", message.body)
        self.assertEqual(set(EmailDelivery.objects.values_list("state", "attempts")), {("submitted", 1)})

    def test_a_failing_provider_is_retried_then_marked_failed(self):
        self.submit()
        with patch("notifications.email.send_mail", side_effect=TimeoutError("smtp timed out")):
            self.assertEqual(email.send_due(), 2)
            delivery = EmailDelivery.objects.order_by("pk").first()
            assert delivery is not None
            self.assertEqual((delivery.state, delivery.attempts, delivery.last_error), ("retry", 1, "TimeoutError"))
            self.assertAlmostEqual((delivery.next_attempt_at - timezone.now()).total_seconds(), 60, delta=5)
            for _ in range(len(email.RETRY_DELAYS)):
                EmailDelivery.objects.update(next_attempt_at=timezone.now())
                email.send_due()
        self.assertEqual(set(EmailDelivery.objects.values_list("state", "attempts")), {("failed", 6)})
        self.assertEqual(mail.outbox, [])

    def test_access_lost_or_a_newer_notice_cancels_the_email(self):
        self.request_update()
        org_services.set_membership_status(
            user=self.golden.users["venue_staff"],
            organization=self.golden.organizations["northfield"],
            status_value="suspended",
        )
        deliver_due()
        staff = EmailDelivery.objects.get(recipient__user=self.golden.users["venue_staff"])
        self.assertEqual(staff.state, "canceled")
        self.assertEqual(email.send_due(), 1)  # only the venue lead, who still has access
        self.assertEqual([m.to for m in mail.outbox], [[self.golden.users["venue_lead"].email]])

    def test_the_check_before_sending_cancels_what_is_no_longer_allowed(self):
        self.submit()
        EmailDelivery.objects.update(state="pending")
        Notice.objects.update(state="retracted")
        self.assertEqual(email.send_due(), 2)
        self.assertEqual(set(EmailDelivery.objects.values_list("state", flat=True)), {"canceled"})
        self.assertEqual(mail.outbox, [])

    def test_the_worker_sends_due_emails_on_its_loop(self):
        self.request_update()
        Worker(poll_interval=0, batch_size=10).run(max_loops=1)
        self.assertEqual(len(mail.outbox), len(VENUE_PEOPLE))


class EmailOffTests(NotificationTestCase):
    def test_with_email_off_nothing_is_queued_or_sent(self):
        self.request_update()
        self.assertFalse(EmailDelivery.objects.exists())
        self.assertEqual(email.send_due(), 0)
        self.assertEqual(mail.outbox, [])


class JobRegistryTests(TestCase):
    def test_a_failing_job_never_stops_the_others(self):
        def broken() -> int:
            raise RuntimeError("boom")

        jobs.register("tests.broken", broken)
        jobs.register("tests.fine", lambda: 3)
        try:
            with self.assertLogs("platform_core.jobs", level="ERROR"):
                results = jobs.run_all()
        finally:
            jobs._jobs.pop("tests.broken")
            jobs._jobs.pop("tests.fine")
        self.assertEqual((results["tests.broken"], results["tests.fine"]), (None, 3))
        self.assertIn("notifications.send_email", jobs.registered())
        with self.assertRaises(ValueError):
            jobs.register("nodot", lambda: 0)
