"""P12.1 venue readiness: checklist states, what the organizer sees, and update requests."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.test import TestCase

from access.selectors import can
from access.tests.golden import Golden, build_golden
from activity.models import ActivityEntry
from audit.models import AuditEntry
from outbox.models import OutboxEvent
from outbox.worker import deliver_due
from platform_core.errors import ApiError
from platform_core.workspace import WorkspaceContext
from readiness import selectors, services
from readiness.models import ReadinessCheck, UpdateRequest
from readiness.services import CheckSpec

from .fixtures import (
    NOW,
    PRIVATE,
    SHARED,
    GoldenReadiness,
    accept,
    build_golden_readiness,
    other_organizer,
    schedule,
)


def contexts(golden: Golden) -> dict[str, WorkspaceContext]:
    """Workspace contexts of the golden actors, as the middleware builds them."""
    from organizations.selectors import eligible_contexts

    return {
        actor: next(c for c in eligible_contexts(golden.users[actor]) if not c.is_individual)
        for actor in ("director", "coordinator", "officials", "club_c", "venue_staff")
    }


class ChecklistStateTests(TestCase):
    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def test_opening_twice_returns_the_existing_checklist(self):
        again, created = services.open_readiness(event=self.ready.event, checks=[CheckSpec("Anything")])
        self.assertFalse(created)
        self.assertEqual(again, self.ready.readiness)
        self.assertEqual(self.ready.readiness.checks.count(), 16)
        opened = OutboxEvent.objects.get(type="readiness.opened")
        self.assertEqual((opened.payload["checks"], opened.payload["shared_checks"]), (16, 14))
        self.assertEqual(opened.organization_id, self.golden.organizations["riverside"].public_id)

    def test_a_checklist_needs_valid_checks(self):
        _, event = schedule(self.golden, name="Second Round")
        for checks in ([], [CheckSpec(" ")], [CheckSpec("x" * 201)], [CheckSpec("A")] * 101):
            with self.subTest(count=len(checks)), self.assertRaises(ApiError):
                services.open_readiness(event=event, checks=checks)

    def test_open_submitted_accepted_or_sent_back(self):
        check = self.ready.check(SHARED[1])
        evidence = services.submit_evidence(check, title="Inspection report", at=NOW)
        self.assertEqual(evidence.check_item, check)
        check.refresh_from_db()
        self.assertEqual((check.state, check.submitted_at), ("submitted", NOW))

        with self.assertRaises(ApiError) as raised:
            services.review_check(check, accepted=False)
        self.assertEqual(raised.exception.fields, {"note": ["Say what the venue should change."]})
        services.review_check(check, accepted=False, note="The report is unsigned.", at=NOW)
        check.refresh_from_db()
        self.assertEqual((check.state, check.note), ("changes_requested", "The report is unsigned."))

        # Resubmitting clears the reviewer's note; accepting ends the check.
        services.submit_evidence(check, title="Signed report", at=NOW + timedelta(hours=1))
        check.refresh_from_db()
        self.assertEqual((check.state, check.note, check.reviewed_at), ("submitted", "", None))
        services.review_check(check, accepted=True, note="ignored", at=NOW + timedelta(hours=2))
        check.refresh_from_db()
        self.assertEqual((check.state, check.note), ("accepted", ""))
        with self.assertRaises(ApiError) as raised:
            services.submit_evidence(check, title="More")
        self.assertEqual(raised.exception.code, "check_already_accepted")
        with self.assertRaises(ApiError) as raised:
            services.review_check(check, accepted=True)
        self.assertEqual(raised.exception.code, "check_not_submitted")

        actions = list(
            AuditEntry.objects.filter(target_id=str(check.public_id)).order_by("id").values_list("action", flat=True)
        )
        self.assertEqual(actions, ["readiness.check_submitted", "readiness.check_reviewed"] * 2)
        reviewed = OutboxEvent.objects.filter(type="readiness.check_reviewed").latest("id")
        self.assertEqual(reviewed.organization_id, self.golden.organizations["northfield"].public_id)
        self.assertEqual(reviewed.payload["state"], "accepted")

    def test_review_notes_and_titles_have_limits(self):
        check = self.ready.check(SHARED[2])
        services.submit_evidence(check, title="Plan", at=NOW)
        with self.assertRaises(ApiError):
            services.review_check(check, accepted=False, note="x" * 301)
        with self.assertRaises(ApiError):
            services.submit_evidence(check, title="")

    def test_the_database_keeps_states_consistent(self):
        check = self.ready.check(SHARED[3])
        cases: list[dict[str, Any]] = [
            {"state": "approved"},
            {"state": "submitted"},
            {"state": "accepted", "submitted_at": NOW},
        ]
        for values in cases:
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                ReadinessCheck.objects.filter(pk=check.pk).update(**values)


class BoardTests(TestCase):
    """What the organizer's page is built from (readiness.selectors.board)."""

    golden: Golden
    ready: GoldenReadiness
    contexts: dict[str, WorkspaceContext]

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)
        cls.contexts = contexts(cls.golden)

    def board(self, actor: str = "director", now: datetime = NOW):
        return selectors.board(self.contexts[actor], now=now)

    def test_the_organizer_sees_only_the_fourteen_shared_checks(self):
        board = self.board()
        [row] = board.rows
        self.assertEqual(row.total, 14)
        self.assertEqual(row.checks, [])  # queue rows carry only the checks needing attention (P12.13)
        detail = selectors.readiness_detail(self.contexts["director"], self.ready.readiness.public_id, now=NOW)
        assert detail is not None
        titles = {c.title for c in detail.checks}
        self.assertEqual(titles, set(SHARED))
        self.assertFalse(titles & set(PRIVATE))
        # The private check's evidence is not counted either.
        self.assertEqual(row.evidence_items, 0)
        self.assertEqual((row.status, row.complete, row.issue), ("pending_review", 0, None))

    def test_ready_when_every_shared_check_is_accepted(self):
        for title in SHARED:
            accept(self.ready.check(title), NOW - timedelta(days=2))
        [row] = self.board().rows
        self.assertEqual((row.status, row.complete, row.evidence_items), ("ready", 14, 14))
        self.assertEqual([(r.region, r.ready, r.total) for r in self.board().regions], [("north_america", 1, 1)])

    def test_needs_attention_for_changes_requested_or_overdue_critical_first(self):
        overdue = self.ready.check(SHARED[5])
        ReadinessCheck.objects.filter(pk=overdue.pk).update(due_at=NOW - timedelta(hours=1))
        critical = self.ready.check(SHARED[0])
        services.submit_evidence(critical, title="Certificate", at=NOW - timedelta(days=1))
        services.review_check(critical, accepted=False, note="Expired.", at=NOW - timedelta(days=1))

        board = self.board()
        [row] = board.rows
        self.assertEqual(row.status, "needs_attention")
        self.assertEqual(row.issue, f"{SHARED[0]}: changes requested (Expired.)")
        self.assertEqual(
            [(a.detail, a.severity) for a in board.attention],
            [(f"{SHARED[0]}: changes requested (Expired.)", "high"), (f"{SHARED[5]} is overdue", "medium")],
        )
        self.assertEqual([c.title for c in row.checks], [SHARED[0], SHARED[5]])  # only the problems
        detail = selectors.readiness_detail(self.contexts["director"], self.ready.readiness.public_id, now=NOW)
        assert detail is not None
        labels = {c.title: (c.state, c.label) for c in detail.checks}
        self.assertEqual(labels[SHARED[5]], ("attention", "Overdue"))
        self.assertEqual(labels[SHARED[1]], ("pending", "Open"))

    def test_todays_activity_is_today_in_the_events_time_zone(self):
        # 16:00 UTC is 09:00 in Sacramento: 08:00 UTC (01:00 local) is today, 06:00 UTC (23:00 local) is yesterday.
        accept(self.ready.check(SHARED[0]), datetime(2027, 6, 10, 8, 0, tzinfo=UTC))
        accept(self.ready.check(SHARED[1]), datetime(2027, 6, 10, 6, 0, tzinfo=UTC))
        services.submit_evidence(self.ready.check(SHARED[2]), title="Plan", at=NOW - timedelta(minutes=30))
        ReadinessCheck.objects.filter(pk=self.ready.check(SHARED[3]).pk).update(due_at=NOW + timedelta(hours=5))
        # The private check, even when submitted today, never appears.
        services.submit_evidence(self.ready.check(PRIVATE[1]), title="Contracts", at=NOW)

        activity = self.board().activity
        self.assertEqual(
            [(a.kind, a.summary) for a in activity],
            [
                ("scheduled", f"Due today: {SHARED[3]}"),
                ("in_progress", f"Evidence submitted for review: {SHARED[2]}"),
                ("completed", f"Readiness check completed: {SHARED[0]}"),
            ],
        )
        self.assertTrue(all(a.time_zone == "America/Los_Angeles" for a in activity))

    def test_a_venue_sharing_nothing_is_pending_without_checks(self):
        _, event = schedule(self.golden, name="Private Round", region="europe", time_zone="Europe/London")
        services.open_readiness(event=event, checks=[CheckSpec("Internal only", shared=False)])
        rows = {row.record.event.name: row for row in self.board().rows}
        self.assertEqual((rows["Private Round"].status, rows["Private Round"].checks), ("pending_review", []))

    def test_other_organizations_see_nothing(self):
        self.assertEqual(self.board("club_c").rows, [])
        self.assertEqual(self.board("venue_staff").rows, [])
        # Another organizer, even with its own event at the same venue, sees only its own.
        elsewhere = other_organizer(self.golden)
        _, event = schedule(self.golden, name="Elsewhere Final", organizer=elsewhere)
        services.open_readiness(event=event, checks=[CheckSpec("Floodlights")])
        names = [row.record.event.name for row in self.board().rows]
        self.assertEqual(names, ["Opening Round"])
        self.assertIsNone(selectors.readiness_record(self.contexts["club_c"], self.ready.readiness.public_id))
        self.assertIsNone(selectors.board(None).rows or None)

    def test_cancelled_events_leave_the_queue(self):
        from competitions.models import Event

        Event.objects.filter(pk=self.ready.event.pk).update(status="cancelled")
        self.assertEqual(self.board().rows, [])

    def test_check_titles_for_consumers(self):
        check = self.ready.check(SHARED[0])
        self.assertEqual(selectors.check_titles([str(check.public_id), "nope"]), {str(check.public_id): SHARED[0]})

    def test_the_policy_engine_lets_only_the_organizers_leads_request_updates(self):
        readiness = self.ready.readiness
        self.assertTrue(can(self.contexts["director"], "readiness.request_update", readiness))
        self.assertTrue(can(self.contexts["coordinator"], "readiness.request_update", readiness))
        self.assertFalse(can(self.contexts["officials"], "readiness.request_update", readiness))
        self.assertFalse(can(self.contexts["venue_staff"], "readiness.view", readiness))


class ReadinessDetailApiTests(TestCase):
    """GET /api/v1/venue-readiness/{id}/: the details panel's checks (P12.13)."""

    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def get(self, actor: str = "director", readiness_id=None):
        url = f"/api/v1/venue-readiness/{readiness_id or self.ready.readiness.public_id}/"
        return self.golden.client(actor).get(url)

    def test_the_panel_gets_the_row_and_every_shared_check_in_order(self):
        services.submit_evidence(self.ready.check(SHARED[1]), title="Plan", at=NOW - timedelta(days=1))
        response = self.get()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["id"], str(self.ready.readiness.public_id))
        self.assertEqual(
            (body["venue"], body["event"], body["status"]), ("Northfield Arena", "Opening Round", "pending_review")
        )
        self.assertEqual((body["checks"], body["evidence_items"]), ({"complete": 0, "total": 14}, 1))
        self.assertEqual([c["title"] for c in body["check_list"]], SHARED)  # private checks never appear
        self.assertEqual(
            body["check_list"][1],
            {
                "id": str(self.ready.check(SHARED[1]).public_id),
                "title": SHARED[1],
                "state": "pending",
                "label": "Submitted",
            },
        )

    def test_it_agrees_with_the_board(self):
        context = contexts(self.golden)["director"]
        [row] = selectors.board(context).rows
        detail = selectors.readiness_detail(context, self.ready.readiness.public_id)
        assert detail is not None
        self.assertEqual(
            (detail.status, detail.issue, detail.total, detail.complete, detail.evidence_items),
            (row.status, row.issue, row.total, row.complete, row.evidence_items),
        )
        # The queue row's checks are exactly the detail's checks that need attention.
        self.assertEqual([c for c in detail.checks if c.state == "attention"], row.checks)

    def test_refusals_hide_other_organizers_readiness(self):
        self.assertEqual(self.get("coordinator").status_code, 200)
        self.assertEqual(self.get(readiness_id=uuid4()).status_code, 404)
        elsewhere = other_organizer(self.golden)
        _, event = schedule(self.golden, name="Elsewhere Final", organizer=elsewhere)
        theirs, _ = services.open_readiness(event=event, checks=[CheckSpec("Floodlights")])
        response = self.get(readiness_id=theirs.public_id)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (404, "not_found"))
        for actor in ("officials", "club_c", "venue_staff"):
            with self.subTest(actor=actor):
                response = self.get(actor)
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (403, "permission_denied"))
        self.assertEqual(self.get("anonymous").status_code, 401)

    def test_a_cancelled_event_is_gone(self):
        from competitions.models import Event

        Event.objects.filter(pk=self.ready.event.pk).update(status="cancelled")
        self.assertEqual(self.get().status_code, 404)


class UpdateRequestApiTests(TestCase):
    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def url(self, readiness_id=None) -> str:
        return f"/api/v1/venue-readiness/{readiness_id or self.ready.readiness.public_id}/update-requests/"

    def post(self, actor: str, body: dict, *, key: str | None = None, readiness_id=None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        return self.golden.client(actor).post(self.url(readiness_id), body, format="json", headers=headers)

    def test_the_organizer_asks_and_the_venue_sees_it_in_its_feed(self):
        deliver_due()
        ActivityEntry.objects.all().delete()
        response = self.post("director", {"message": "  Upload the renewed certificate.  "})
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["message"], "Upload the renewed certificate.")
        self.assertEqual(body["readiness_id"], str(self.ready.readiness.public_id))
        update = UpdateRequest.objects.get(public_id=body["id"])
        self.assertEqual(update.requested_by_organization, self.golden.organizations["riverside"])

        # Audited and published without the free-text message.
        entry = AuditEntry.objects.get(action="readiness.update_requested")
        self.assertEqual(entry.details, {"request": body["id"]})
        event = OutboxEvent.objects.get(type="readiness.update_requested")
        self.assertNotIn("message", event.payload)
        self.assertEqual(event.organization_id, self.golden.organizations["northfield"].public_id)

        deliver_due()
        northfield = ActivityEntry.objects.filter(organization_id=self.golden.organizations["northfield"].public_id)
        self.assertEqual(
            list(northfield.values_list("summary", flat=True)),
            ["Riverside Invitational asked for a readiness update for Opening Round."],
        )
        self.assertFalse(ActivityEntry.objects.filter(organization_id=self.golden.organizations["riverside"].public_id))

    def test_a_retry_with_the_same_key_does_not_ask_twice(self):
        key = str(uuid4())
        first = self.post("coordinator", {"message": "Please update."}, key=key)
        again = self.post("coordinator", {"message": "Please update."}, key=key)
        self.assertEqual((first.status_code, again.status_code), (201, 201))
        self.assertEqual(again["Idempotent-Replayed"], "true")
        self.assertEqual(UpdateRequest.objects.count(), 1)
        missing = self.golden.client("director").post(self.url(), {"message": "x"}, format="json")
        self.assertEqual(missing.json()["error"]["code"], "idempotency_key_required")

    def test_messages_are_required_and_limited(self):
        for message, status in [("   ", 400), ("x" * 501, 400), ("x" * 500, 201)]:
            with self.subTest(length=len(message)):
                response = self.post("director", {"message": message})
                self.assertEqual(response.status_code, status, response.content)
                if status == 400:
                    self.assertIn("message", response.json()["error"]["fields"])

    def test_refusals_hide_other_organizers_readiness(self):
        self.assertEqual(self.post("director", {"message": "x"}, readiness_id=uuid4()).status_code, 404)
        elsewhere = other_organizer(self.golden)
        _, event = schedule(self.golden, name="Elsewhere Final", organizer=elsewhere)
        theirs, _ = services.open_readiness(event=event, checks=[CheckSpec("Floodlights")])
        response = self.post("director", {"message": "x"}, readiness_id=theirs.public_id)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (404, "not_found"))
        for actor in ("officials", "club_c", "venue_staff"):
            with self.subTest(actor=actor):
                response = self.post(actor, {"message": "x"})
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (403, "permission_denied"))
        self.assertEqual(self.golden.client("anonymous").post(self.url(), {}, format="json").status_code, 401)
        self.assertEqual(UpdateRequest.objects.count(), 0)

    def test_a_role_that_loses_the_permission_on_a_visible_record_gets_403(self):
        from access.services import revoke_permission

        revoke_permission("comp_manager", "readiness.request_update")
        response = self.post("director", {"message": "x"})
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (403, "permission_denied"))


class CheckReviewApiTests(TestCase):
    """P12.10: the organizer accepts a venue's submitted check, or sends it back."""

    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def submitted(self, title: str = SHARED[1]) -> ReadinessCheck:
        check = self.ready.check(title)
        services.submit_evidence(check, title="Inspection report", at=NOW)
        return check

    def post(self, actor: str, check_id, body: dict, *, key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        url = f"/api/v1/readiness-checks/{check_id}/review/"
        return self.golden.client(actor).post(url, body, format="json", headers=headers)

    def test_accepting_completes_the_check_and_tells_the_venue(self):
        check = self.submitted()
        deliver_due()
        ActivityEntry.objects.all().delete()
        response = self.post("director", check.public_id, {"accepted": True, "note": "Looks good"})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(
            (body["id"], body["readiness_id"], body["state"], body["note"]),
            (str(check.public_id), str(self.ready.readiness.public_id), "accepted", ""),
        )
        self.assertIsNotNone(body["reviewed_at"])
        check.refresh_from_db()
        self.assertEqual((check.state, check.note), ("accepted", ""))

        entry = AuditEntry.objects.filter(action="readiness.check_reviewed").latest("id")
        self.assertEqual(entry.details, {"state": "accepted"})
        self.assertEqual(entry.actor_id, self.golden.users["director"].public_id)
        deliver_due()
        northfield = ActivityEntry.objects.filter(organization_id=self.golden.organizations["northfield"].public_id)
        self.assertEqual(
            list(northfield.values_list("summary", flat=True)), [f"Riverside Invitational accepted {SHARED[1]}."]
        )

    def test_sending_back_needs_a_reason_and_shows_on_the_page(self):
        check = self.submitted(SHARED[2])
        for note in ("", "   ", "x" * 301):
            with self.subTest(length=len(note)):
                response = self.post("reviewer", check.public_id, {"accepted": False, "note": note})
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("note", response.json()["error"]["fields"])
        self.assertEqual(self.post("reviewer", check.public_id, {}).status_code, 400)

        response = self.post("reviewer", check.public_id, {"accepted": False, "note": " The report is unsigned. "})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            (response.json()["state"], response.json()["note"]), ("changes_requested", "The report is unsigned.")
        )
        deliver_due()
        self.assertTrue(
            ActivityEntry.objects.filter(summary=f"Riverside Invitational requested changes to {SHARED[2]}.").exists()
        )

        # The page agrees: the venue needs attention, with the reason, and it is today's activity.
        board = selectors.board(contexts(self.golden)["director"])  # the review happened now
        row = board.rows[0]
        self.assertEqual(row.status, selectors.NEEDS_ATTENTION)
        self.assertEqual(row.issue, f"{SHARED[2]}: changes requested (The report is unsigned.)")
        self.assertIn(check.public_id, [item.id for item in board.attention])
        self.assertIn(f"Changes requested: {SHARED[2]}", [item.summary for item in board.activity])

    def test_only_submitted_checks_can_be_reviewed(self):
        open_check = self.ready.check(SHARED[3])
        response = self.post("director", open_check.public_id, {"accepted": True})
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "check_not_submitted"))
        accepted = self.submitted(SHARED[4])
        self.assertEqual(self.post("director", accepted.public_id, {"accepted": True}).status_code, 200)
        again = self.post("director", accepted.public_id, {"accepted": False, "note": "Changed my mind"})
        self.assertEqual((again.status_code, again.json()["error"]["code"]), (409, "check_not_submitted"))

    def test_a_retry_with_the_same_key_reviews_once(self):
        check = self.submitted(SHARED[5])
        key = str(uuid4())
        first = self.post("director", check.public_id, {"accepted": True}, key=key)
        again = self.post("director", check.public_id, {"accepted": True}, key=key)
        self.assertEqual((first.status_code, again.status_code), (200, 200))
        self.assertEqual(again["Idempotent-Replayed"], "true")
        self.assertEqual(
            AuditEntry.objects.filter(action="readiness.check_reviewed", target_id=str(check.public_id)).count(), 1
        )

    def test_refusals_hide_private_and_other_organizers_checks(self):
        private = self.ready.check(PRIVATE[0])  # submitted, but never shared with the organizer
        self.assertEqual(private.state, "submitted")
        for check_id in (private.public_id, uuid4()):
            with self.subTest(check_id=check_id):
                response = self.post("director", check_id, {"accepted": True})
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (404, "not_found"))
        private.refresh_from_db()
        self.assertEqual(private.state, "submitted")

        elsewhere = other_organizer(self.golden)
        _, event = schedule(self.golden, name="Elsewhere Final", organizer=elsewhere)
        theirs, _ = services.open_readiness(event=event, checks=[CheckSpec("Floodlights")])
        their_check = theirs.checks.get()
        services.submit_evidence(their_check, title="Test report", at=NOW)
        self.assertEqual(self.post("director", their_check.public_id, {"accepted": True}).status_code, 404)

        check = self.submitted(SHARED[6])
        for actor in ("officials", "club_c", "venue_staff"):
            with self.subTest(actor=actor):
                response = self.post(actor, check.public_id, {"accepted": True})
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (403, "permission_denied"))
        anonymous = self.golden.client("anonymous").post(f"/api/v1/readiness-checks/{check.public_id}/review/", {})
        self.assertEqual(anonymous.status_code, 401)
        check.refresh_from_db()
        self.assertEqual(check.state, "submitted")

    def test_cancelled_events_cannot_be_reviewed(self):
        from competitions.models import Event

        check = self.submitted(SHARED[7])
        Event.objects.filter(pk=self.ready.event.pk).update(status="cancelled")
        self.assertEqual(self.post("director", check.public_id, {"accepted": True}).status_code, 404)

    def test_a_role_without_review_gets_403_on_a_visible_check(self):
        # The competition manager sees the venue's readiness but does not review it: that is
        # READINESS_REVIEWER's (D-058), which the director also holds.
        check = self.submitted(SHARED[8])
        response = self.post("coordinator", check.public_id, {"accepted": True})
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (403, "permission_denied"))
        self.assertEqual(self.post("director", check.public_id, {"accepted": True}).status_code, 200)


class ReadinessSetupApiTests(TestCase):
    """P12.12: the organizer sets up an upcoming event venue's checklist (D-049)."""

    golden: Golden
    ready: GoldenReadiness
    event: Any

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)
        _, cls.event = schedule(cls.golden, name="Semi Final", starts_at=datetime.now(UTC) + timedelta(days=9))

    def cancelled(self) -> Any:
        from competitions.models import Event

        _, event = schedule(self.golden, name="Called Off")
        Event.objects.filter(pk=event.pk).update(status="cancelled")
        event.refresh_from_db()
        return event

    def options(self, actor: str = "director"):
        return self.golden.client(actor).get("/api/v1/venue-readiness/setup-options/")

    def post(self, actor: str, body: dict, *, key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        return self.golden.client(actor).post("/api/v1/venue-readiness/", body, format="json", headers=headers)

    def body(self, event=None, **overrides: Any) -> dict:
        return {
            "event_id": str((event or self.event).public_id),
            "checks": [{"title": "Fire safety inspection", "critical": True}, {"title": " Floodlight test "}],
            **overrides,
        }

    def test_options_list_upcoming_events_without_a_checklist_and_the_suggested_checks(self):
        cancelled = self.cancelled()
        _, past = schedule(self.golden, name="Last Season", starts_at=datetime(2020, 5, 1, tzinfo=UTC))
        elsewhere = other_organizer(self.golden)
        schedule(self.golden, name="Elsewhere Final", organizer=elsewhere)
        response = self.options()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        # The golden event already has a checklist; cancelled, past and other organizers' events are left out.
        self.assertEqual([event["name"] for event in body["events"]], ["Semi Final"])
        self.assertEqual(body["events_total"], 1)
        first = body["events"][0]
        self.assertEqual((first["venue"], first["competition"]), ("Northfield Arena", "Semi Final Cup"))
        suggested = body["suggested_checks"]
        self.assertEqual(len(suggested), len(services.SUGGESTED_CHECKS))
        self.assertEqual(suggested[0], {"title": "Stadium safety certificate", "critical": True})
        self.assertNotIn(str(cancelled.public_id), [event["id"] for event in body["events"]])
        self.assertNotIn(str(past.public_id), [event["id"] for event in body["events"]])

    def test_the_organizer_sets_it_up_and_it_appears_on_the_page(self):
        due = (self.event.starts_at - timedelta(days=2)).isoformat()
        response = self.post("coordinator", self.body(due_at=due))
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(
            (body["event"], body["venue"], body["status"]), ("Semi Final", "Northfield Arena", "pending_review")
        )
        self.assertEqual([c["title"] for c in body["check_list"]], ["Fire safety inspection", "Floodlight test"])
        checks = list(ReadinessCheck.objects.filter(readiness__public_id=body["id"]))
        self.assertTrue(all(check.shared for check in checks))
        self.assertEqual([check.critical for check in checks], [True, False])
        self.assertTrue(all(check.due_at == self.event.starts_at - timedelta(days=2) for check in checks))

        entry = AuditEntry.objects.get(action="readiness.opened", target_id=body["id"])
        self.assertEqual(entry.details["checks"], 2)
        self.assertTrue(OutboxEvent.objects.filter(type="readiness.opened", payload__readiness_id=body["id"]))
        # It leaves the options and joins the queue.
        self.assertEqual(self.options().json()["events"], [])
        venues = self.golden.client("director").get("/api/v1/organizer/venues/").json()
        self.assertIn(body["id"], [row["id"] for row in venues["venues"]])

    def test_a_second_set_up_returns_the_existing_checklist(self):
        first = self.post("director", self.body())
        again = self.post("director", self.body(checks=[{"title": "Something else"}]))
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(again.json()["id"], first.json()["id"])
        self.assertEqual(len(again.json()["check_list"]), 2)
        key = str(uuid4())
        _, other = schedule(self.golden, name="Final", starts_at=datetime.now(UTC) + timedelta(days=20))
        replayed = [self.post("director", self.body(other), key=key) for _ in range(2)]
        self.assertEqual([r.status_code for r in replayed], [201, 201])
        self.assertEqual(replayed[1]["Idempotent-Replayed"], "true")
        self.assertEqual(AuditEntry.objects.filter(action="readiness.opened").count(), 3)

    def test_checks_are_validated(self):
        cases: list[dict[str, Any]] = [
            {"checks": []},
            {"checks": [{"title": "   "}]},
            {"checks": [{"title": "x" * 201}]},
            {"checks": [{"title": f"Check {n}"} for n in range(101)]},
            {"checks": [{"title": "Floodlight test"}, {"title": "floodlight TEST"}]},
            {"due_at": (self.event.starts_at + timedelta(hours=1)).isoformat()},
            {"due_at": "2020-01-01T00:00:00Z"},
            {"event_id": "not-a-uuid"},
        ]
        for overrides in cases:
            with self.subTest(overrides=str(overrides)[:60]):
                response = self.post("director", self.body(**overrides))
                self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(ReadinessCheck.objects.filter(readiness__event=self.event).exists())

    def test_only_upcoming_events_of_your_own(self):
        self.assertEqual(self.post("director", self.body(event_id=str(uuid4()))).status_code, 404)
        elsewhere = other_organizer(self.golden)
        _, theirs = schedule(self.golden, name="Elsewhere Final", organizer=elsewhere)
        self.assertEqual(self.post("director", self.body(theirs)).status_code, 404)
        cancelled = self.cancelled()
        _, past = schedule(self.golden, name="Last Season", starts_at=datetime(2020, 5, 1, tzinfo=UTC))
        for event in (cancelled, past):
            with self.subTest(event=event.name):
                response = self.post("director", self.body(event))
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "event_not_upcoming"))
        for actor in ("officials", "club_c", "venue_staff"):
            with self.subTest(actor=actor):
                self.assertEqual(self.post(actor, self.body()).status_code, 403)
                self.assertEqual(self.options(actor).status_code, 403)
        self.assertEqual(self.golden.client("anonymous").get("/api/v1/venue-readiness/setup-options/").status_code, 401)
        self.assertFalse(ReadinessCheck.objects.filter(readiness__event=self.event).exists())


class VenueSideApiTests(TestCase):
    """P12.11 and P12.5 (D-050): the venue reads its own readiness and submits evidence."""

    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def screen(self, actor: str = "venue_staff"):
        return self.golden.client(actor).get("/api/v1/venue/readiness/")

    def detail(self, actor: str = "venue_staff", readiness_id=None):
        return self.golden.client(actor).get(
            f"/api/v1/venue/readiness/{readiness_id or self.ready.readiness.public_id}/"
        )

    def submit(self, check_id, title: str = "Certificate 2027", *, actor: str = "venue_staff", key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        url = f"/api/v1/readiness-checks/{check_id}/evidence/"
        return self.golden.client(actor).post(url, {"title": title}, format="json", headers=headers)

    def test_the_venue_sees_its_events_with_every_check_and_the_requests(self):
        services.request_update(
            self.ready.readiness,
            message="Upload the renewed certificate.",
            actor=self.golden.users["director"],
            context=contexts(self.golden)["director"],
        )
        # Another venue's event is never listed.
        elsewhere = services.open_readiness(
            event=schedule(self.golden, name="Away Day", venue=other_venue())[1], checks=[CheckSpec("Floodlights")]
        )[0]
        response = self.screen()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["venue"], "Northfield Arena")
        self.assertEqual([e["event"] for e in body["events"]], ["Opening Round"])
        event = body["events"][0]
        # Every check counts for the venue: 16, the private two included (the organizer sees 14).
        self.assertEqual(event["checks"]["total"], 16)
        self.assertEqual((event["organizer"], event["competition"]), ("Riverside Invitational", "Opening Round Cup"))
        self.assertEqual(body["summary"]["total"], 1)
        self.assertEqual(body["events_total"], 1)
        self.assertEqual([r["message"] for r in body["requests"]], ["Upload the renewed certificate."])
        self.assertEqual(body["requests"][0]["organizer"], "Riverside Invitational")
        self.assertNotIn(str(elsewhere.public_id), str(body))

    def test_the_checklist_shows_private_checks_reasons_and_what_can_be_submitted(self):
        submitted = self.ready.check(SHARED[1])
        services.submit_evidence(submitted, title="Plan v1")
        services.review_check(submitted, accepted=False, note="Add the north stand.")
        accept(self.ready.check(SHARED[2]), datetime.now(UTC))
        response = self.detail()
        self.assertEqual(response.status_code, 200, response.content)
        checks = {c["title"]: c for c in response.json()["check_list"]}
        self.assertEqual(len(checks), 16)
        self.assertEqual([title for title, c in checks.items() if not c["shared"]], PRIVATE)
        self.assertEqual(
            (checks[SHARED[1]]["label"], checks[SHARED[1]]["note"]), ("Changes requested", "Add the north stand.")
        )
        self.assertFalse(checks[SHARED[2]]["can_submit"])
        self.assertTrue(checks[SHARED[3]]["can_submit"])
        self.assertEqual(checks[PRIVATE[0]]["evidence_items"], 1)

    def test_the_venue_submits_evidence_and_the_organizer_sees_shared_checks_only(self):
        shared, private = self.ready.check(SHARED[3]), self.ready.check(PRIVATE[1])
        response = self.submit(shared.public_id, "  Floodlight test report  ")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(
            (response.json()["title"], response.json()["check_state"]), ("Floodlight test report", "submitted")
        )
        self.assertEqual(self.submit(private.public_id).status_code, 201)
        shared.refresh_from_db()
        self.assertEqual(shared.state, "submitted")
        self.assertTrue(AuditEntry.objects.filter(action="readiness.check_submitted", target_id=str(shared.public_id)))

        organizer = self.golden.client("director").get(f"/api/v1/venue-readiness/{self.ready.readiness.public_id}/")
        labels = {c["title"]: c["label"] for c in organizer.json()["check_list"]}
        self.assertEqual(labels[SHARED[3]], "Submitted")
        self.assertNotIn(PRIVATE[1], labels)

    def test_after_changes_are_requested_the_venue_submits_again(self):
        check = self.ready.check(SHARED[4])
        services.submit_evidence(check, title="v1")
        services.review_check(check, accepted=False, note="Wrong year.")
        self.assertEqual(self.submit(check.public_id, "v2").status_code, 201)
        check.refresh_from_db()
        self.assertEqual((check.state, check.note), ("submitted", ""))
        accept(check, datetime.now(UTC))
        response = self.submit(check.public_id, "v3")
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "check_already_accepted"))

    def test_titles_are_required_and_retries_submit_once(self):
        check = self.ready.check(SHARED[5])
        for title in ("   ", "x" * 201):
            with self.subTest(length=len(title)):
                self.assertEqual(self.submit(check.public_id, title).status_code, 400)
        key = str(uuid4())
        first, again = self.submit(check.public_id, key=key), self.submit(check.public_id, key=key)
        self.assertEqual((first.status_code, again.status_code), (201, 201))
        self.assertEqual(again["Idempotent-Replayed"], "true")
        self.assertEqual(check.evidence.count(), 1)

    def test_refusals_hide_other_venues_and_keep_organizers_out(self):
        theirs = services.open_readiness(
            event=schedule(self.golden, name="Away Day", venue=other_venue())[1], checks=[CheckSpec("Floodlights")]
        )[0]
        self.assertEqual(self.detail(readiness_id=theirs.public_id).status_code, 404)
        self.assertEqual(self.submit(theirs.checks.get().public_id).status_code, 404)
        self.assertEqual(self.detail(readiness_id=uuid4()).status_code, 404)
        # The organizer reviews; it never reads the venue's view or submits for it.
        for actor in ("director", "coordinator", "club_c"):
            with self.subTest(actor=actor):
                self.assertEqual(self.screen(actor).status_code, 403)
                self.assertEqual(self.detail(actor).status_code, 403)
                self.assertEqual(self.submit(self.ready.check(SHARED[6]).public_id, actor=actor).status_code, 403)
        self.assertEqual(self.golden.client("anonymous").get("/api/v1/venue/readiness/").status_code, 401)

    def test_a_cancelled_event_leaves_the_venues_page(self):
        from competitions.models import Event

        Event.objects.filter(pk=self.ready.event.pk).update(status="cancelled")
        self.assertEqual(self.screen().json()["events"], [])
        self.assertEqual(self.detail().status_code, 404)
        self.assertEqual(self.submit(self.ready.check(SHARED[7]).public_id).status_code, 404)


def other_venue() -> Any:
    from organizations.services import ensure_organization

    return ensure_organization(name="Southgate Oval", kind="venue", jurisdiction="US-CA")
