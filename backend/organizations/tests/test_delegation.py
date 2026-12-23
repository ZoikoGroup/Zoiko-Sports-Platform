"""P12.3 (D-058, D-062): delegation rules, step-up, privileged grants awaiting a second owner,
members asking for a role, ownership transfers and 72-hour invitations, on the golden event."""

import re
from datetime import timedelta
from io import StringIO
from uuid import uuid4

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from access.tests.golden import PASSWORD, Golden, build_golden
from accounts.models import User
from accounts.services import STEP_UP_SESSION_KEY
from activity.models import ActivityEntry
from organizations import services
from organizations.models import AccessRequest, Invitation, Membership, Organization
from outbox.worker import deliver_due
from platform_core.errors import ApiError

SCREEN = "/api/v1/organizer/team-access/"
INVITE = "/api/v1/invitations/"
STEP_UP = "/api/v1/me/step-up/"
REQUESTS = "/api/v1/access-requests/"


def member_url(membership: Membership, action: str = "") -> str:
    return f"/api/v1/memberships/{membership.public_id}/{action}"


def request_url(request_id: str, action: str) -> str:
    return f"{REQUESTS}{request_id}/{action}/"


class DelegationTestCase(TestCase):
    golden: Golden
    riverside: Organization

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.riverside = cls.golden.organizations["riverside"]
        # A second owner, so a privileged grant has someone to approve it (D-058).
        second = User.objects.create_user("second_owner@golden.test", PASSWORD, full_name="Second Owner")
        services.grant_membership(user=second, organization=cls.riverside, role="org_owner")
        cls.golden.users["second_owner"] = second
        cls.golden.acting["second_owner"] = "riverside"

    def membership(self, actor: str) -> Membership:
        return Membership.objects.get(user=self.golden.users[actor], organization=self.riverside)

    def client_for(self, actor: str, *, step_up: bool = False):
        client = self.golden.client(actor)
        if step_up:
            response = client.post(STEP_UP, {"password": PASSWORD}, format="json")
            self.assertEqual(response.status_code, 200, response.content)
        return client

    def send(self, client, method: str, url: str, body: dict | None = None):
        with self.captureOnCommitCallbacks(execute=True):
            return getattr(client, method)(url, body or {}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))

    def roles(self, actor: str) -> list[str]:
        return services.roles_of(self.membership(actor))

    def feed(self) -> list[str]:
        deliver_due()
        return list(
            ActivityEntry.objects.filter(organization_id=self.riverside.public_id)
            .order_by("-occurred_at", "-id")
            .values_list("summary", flat=True)
        )


class StepUpTests(DelegationTestCase):
    def test_the_password_is_confirmed_for_five_minutes(self):
        client = self.golden.client("owner")
        wrong = client.post(STEP_UP, {"password": "not-it"}, format="json")
        self.assertEqual((wrong.status_code, wrong.json()["error"]["code"]), (400, "invalid_password"))
        right = client.post(STEP_UP, {"password": PASSWORD}, format="json")
        self.assertEqual(right.status_code, 200, right.content)
        coordinator = self.membership("coordinator")
        body = {"roles": ["comp_manager", "event_lead"], "version": 1}
        self.assertEqual(self.send(client, "patch", member_url(coordinator), body).status_code, 202)

        # Six minutes later the confirmation no longer counts.
        session = client.session
        session[STEP_UP_SESSION_KEY] = (timezone.now() - timedelta(minutes=6)).isoformat()
        session.save()
        viewer = self.membership("viewer")
        late = self.send(client, "patch", member_url(viewer), {"roles": ["org_viewer", "event_lead"], "version": 1})
        self.assertEqual((late.status_code, late.json()["error"]["code"]), (403, "step_up_required"))


class PrivilegedGrantTests(DelegationTestCase):
    def test_a_second_owner_approves_a_privileged_role(self):
        coordinator = self.membership("coordinator")
        body = {"roles": ["comp_manager", "event_lead"], "version": 1}
        no_step_up = self.send(self.client_for("owner"), "patch", member_url(coordinator), body)
        self.assertEqual((no_step_up.status_code, no_step_up.json()["error"]["code"]), (403, "step_up_required"))

        asked = self.send(self.client_for("owner", step_up=True), "patch", member_url(coordinator), body)
        self.assertEqual(asked.status_code, 202, asked.content)
        request = asked.json()
        self.assertEqual(
            (request["kind"], request["status"], [r["code"] for r in request["roles"]]),
            ("role_change", "pending", ["comp_manager", "event_lead"]),
        )
        self.assertFalse(request["can_decide"])  # never your own request
        self.assertEqual(self.roles("coordinator"), ["comp_manager"])  # nothing changes yet

        screen = self.client_for("second_owner").get(SCREEN).json()
        self.assertEqual(screen["summary"]["reviews_due"], 1)
        self.assertEqual(
            [(r["id"], r["can_decide"], r["awaits_security"]) for r in screen["requests"]],
            [(request["id"], True, False)],
        )
        # The access administrator can't approve a privileged grant.
        admin = self.send(self.client_for("access_manager"), "post", request_url(request["id"], "approve"))
        self.assertEqual((admin.status_code, admin.json()["error"]["code"]), (403, "not_approver"))
        own = self.send(self.client_for("owner", step_up=True), "post", request_url(request["id"], "approve"))
        self.assertEqual(own.json()["error"]["code"], "not_approver")
        second = self.client_for("second_owner")
        self.assertEqual(
            self.send(second, "post", request_url(request["id"], "approve")).json()["error"]["code"],
            "step_up_required",
        )

        approved = self.send(
            self.client_for("second_owner", step_up=True), "post", request_url(request["id"], "approve")
        )
        self.assertEqual((approved.status_code, approved.json()["status"]), (200, "approved"), approved.content)
        self.assertEqual(self.roles("coordinator"), ["comp_manager", "event_lead"])
        self.assertEqual(self.membership("coordinator").version, 2)
        again = self.send(self.client_for("second_owner", step_up=True), "post", request_url(request["id"], "approve"))
        self.assertEqual((again.status_code, again.json()["error"]["code"]), (409, "request_closed"))
        feed = self.feed()
        self.assertIn(
            "Coordinator being given Competition manager, Event lead in Riverside Invitational awaits a second "
            "owner's approval.",
            feed,
        )
        self.assertIn("A privileged role change for Coordinator in Riverside Invitational was approved.", feed)

    def test_the_member_concerned_never_approves_their_own_grant(self):
        # An owner given a privileged role can't approve it, even though they are an owner.
        target = self.membership("second_owner")
        body = {"roles": ["org_owner", "access_admin"], "version": 1}
        asked = self.send(self.client_for("owner", step_up=True), "patch", member_url(target), body)
        self.assertEqual(asked.status_code, 202, asked.content)
        decided = self.send(
            self.client_for("second_owner", step_up=True), "post", request_url(asked.json()["id"], "approve")
        )
        self.assertEqual(decided.json()["error"]["code"], "not_approver")
        # Nobody else can: Security decides (D-062).
        self.assertTrue(self.client_for("owner").get(SCREEN).json()["requests"][0]["awaits_security"])
        out = StringIO()
        call_command("organizations", "list-requests", str(self.riverside.public_id), stdout=out)
        self.assertIn("awaits Security", out.getvalue())
        call_command("organizations", "approve-request", asked.json()["id"], stdout=out)
        self.assertEqual(self.roles("second_owner"), ["org_owner", "access_admin"])

    def test_a_second_owner_declines_and_nothing_changes(self):
        coordinator = self.membership("coordinator")
        asked = self.send(
            self.client_for("owner", step_up=True),
            "patch",
            member_url(coordinator),
            {"roles": ["comp_manager", "schedule_reviewer"], "version": 1},
        )
        declined = self.send(
            self.client_for("second_owner"), "post", request_url(asked.json()["id"], "decline"), {"note": "Not yet"}
        )
        self.assertEqual((declined.status_code, declined.json()["status"]), (200, "declined"))
        self.assertEqual(self.roles("coordinator"), ["comp_manager"])
        self.assertEqual(AccessRequest.objects.get().decision_note, "Not yet")

    def test_a_member_changed_since_the_request_cancels_it(self):
        coordinator = self.membership("coordinator")
        asked = self.send(
            self.client_for("owner", step_up=True),
            "patch",
            member_url(coordinator),
            {"roles": ["comp_manager", "event_lead"], "version": 1},
        )
        self.send(
            self.client_for("access_manager"), "patch", member_url(coordinator), {"role": "org_viewer", "version": 1}
        )
        stale = self.send(
            self.client_for("second_owner", step_up=True), "post", request_url(asked.json()["id"], "approve")
        )
        self.assertEqual((stale.status_code, stale.json()["status"]), (200, "canceled"), stale.content)
        self.assertIn("changed since", stale.json()["decision_note"])
        self.assertEqual(AccessRequest.objects.get().status, AccessRequest.Status.CANCELED)
        self.assertEqual(self.roles("coordinator"), ["org_viewer"])

    def test_an_expired_request_can_no_longer_be_approved_and_can_be_made_again(self):
        coordinator = self.membership("coordinator")
        body = {"roles": ["comp_manager", "event_lead"], "version": 1}
        owner = self.client_for("owner", step_up=True)
        first = self.send(owner, "patch", member_url(coordinator), body).json()
        self.assertEqual(
            self.send(owner, "patch", member_url(coordinator), body).json()["error"]["code"], "request_pending"
        )
        AccessRequest.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        expired = self.send(self.client_for("second_owner", step_up=True), "post", request_url(first["id"], "approve"))
        self.assertEqual((expired.status_code, expired.json()["error"]["code"]), (409, "request_expired"))
        self.assertEqual(self.client_for("owner").get(SCREEN).json()["requests"], [])
        again = self.send(owner, "patch", member_url(coordinator), body)
        self.assertEqual(again.status_code, 202, again.content)

    def test_an_invitation_with_a_privileged_role_is_sent_once_approved(self):
        payload = {"email": "lead@golden.test", "roles": ["event_lead", "org_viewer"], "message": "Welcome"}
        asked = self.send(self.client_for("owner", step_up=True), "post", INVITE, payload)
        self.assertEqual((asked.status_code, asked.json()["kind"]), (202, "invitation"), asked.content)
        self.assertEqual((len(mail.outbox), Invitation.objects.count()), (0, 0))
        approved = self.send(
            self.client_for("second_owner", step_up=True), "post", request_url(asked.json()["id"], "approve")
        )
        self.assertEqual(approved.status_code, 200, approved.content)
        invitation = Invitation.objects.get()
        self.assertEqual(services.invitation_roles(invitation), ["event_lead", "org_viewer"])
        self.assertEqual(invitation.invited_by, self.golden.users["owner"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Welcome", mail.outbox[0].body)
        self.assertEqual(AccessRequest.objects.get().message, "")  # the note is not kept after the decision


class InvitationTests(DelegationTestCase):
    def test_several_roles_and_the_inviter_is_rechecked_on_acceptance(self):
        payload = {"email": "pair@golden.test", "roles": ["comp_manager", "org_viewer"]}
        response = self.send(self.client_for("access_manager"), "post", INVITE, payload)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual([r["code"] for r in response.json()["roles"]], ["comp_manager", "org_viewer"])
        invitation = Invitation.objects.get()
        self.assertAlmostEqual(invitation.expires_at - timezone.now(), timedelta(hours=72), delta=timedelta(seconds=30))
        token = re.search(r"#token=([\w-]+)", str(mail.outbox[0].body)).group(1)  # type: ignore[union-attr]
        self.assertIn("as Competition manager, Organization viewer.", str(mail.outbox[0].body))

        # The access administrator loses the role before the invitation is accepted (D-058).
        services.grant_membership(
            user=self.golden.users["access_manager"], organization=self.riverside, role="org_viewer"
        )
        newcomer = User.objects.create_user("pair@golden.test", PASSWORD, full_name="Pat Pair")
        with self.assertRaises(ApiError) as refused:
            services.accept_invitation(token=token, user=newcomer)
        self.assertEqual(refused.exception.code, "invitation_invalid")

        # Given by an owner instead, it is accepted with every role.
        services.grant_membership(
            user=self.golden.users["access_manager"], organization=self.riverside, role="access_admin"
        )
        membership = services.accept_invitation(token=token, user=newcomer)
        self.assertEqual(services.roles_of(membership), ["comp_manager", "org_viewer"])

    def test_resend_replaces_the_link(self):
        first = self.send(
            self.client_for("access_manager"), "post", INVITE, {"email": "again@golden.test", "role": "org_viewer"}
        )
        Invitation.objects.update(expires_at=timezone.now() - timedelta(hours=1))
        resent = self.send(self.client_for("access_manager"), "post", f"{INVITE}{first.json()['id']}/resend/")
        self.assertEqual(resent.status_code, 201, resent.content)
        old, new = Invitation.objects.order_by("pk")
        self.assertEqual((old.status, new.status), (Invitation.Status.REVOKED, Invitation.Status.PENDING))
        self.assertGreater(new.expires_at, timezone.now() + timedelta(hours=71))
        self.assertEqual(len(mail.outbox), 2)

    def test_an_access_admin_cannot_handle_an_owners_privileged_invitation(self):
        invitation, _ = services.create_invitation(
            organization=self.riverside,
            email="lead@golden.test",
            role="event_lead",
            invited_by=self.golden.users["owner"],
        )
        for action in ("resend", "revoke"):
            with self.subTest(action=action):
                response = self.send(
                    self.client_for("access_manager"), "post", f"{INVITE}{invitation.public_id}/{action}/"
                )
                self.assertEqual(response.json()["error"]["code"], "protected_member")


class AccessRequestTests(DelegationTestCase):
    def test_a_member_asks_and_an_access_admin_approves(self):
        client = self.client_for("coordinator")
        asked = self.send(client, "post", REQUESTS, {"roles": ["org_viewer", "comp_manager"], "reason": "Reports"})
        self.assertEqual(asked.status_code, 201, asked.content)
        body = asked.json()
        self.assertEqual(([r["code"] for r in body["roles"]], body["can_cancel"]), (["org_viewer"], True))
        self.assertEqual(
            self.send(client, "post", REQUESTS, {"roles": ["org_viewer"]}).json()["error"]["code"], "request_pending"
        )
        self.assertEqual(
            self.send(client, "post", request_url(body["id"], "approve")).json()["error"]["code"], "not_approver"
        )

        approved = self.send(self.client_for("access_manager"), "post", request_url(body["id"], "approve"))
        self.assertEqual(approved.status_code, 200, approved.content)
        self.assertEqual(self.roles("coordinator"), ["comp_manager", "org_viewer"])
        self.assertIn("Coordinator asked for Organization viewer in Riverside Invitational.", self.feed())

    def test_a_privileged_role_an_owner_approves_waits_for_a_second_owner(self):
        asked = self.send(self.client_for("coordinator"), "post", REQUESTS, {"roles": ["event_lead"]}).json()
        admin = self.send(self.client_for("access_manager"), "post", request_url(asked["id"], "approve"))
        self.assertEqual(admin.json()["error"]["code"], "not_approver")
        forwarded = self.send(self.client_for("owner", step_up=True), "post", request_url(asked["id"], "approve"))
        self.assertEqual((forwarded.status_code, forwarded.json()["status"]), (200, "approved"), forwarded.content)
        self.assertEqual(self.roles("coordinator"), ["comp_manager"])
        grant = AccessRequest.objects.get(kind=AccessRequest.Kind.ROLE_CHANGE)
        approved = self.send(
            self.client_for("second_owner", step_up=True), "post", request_url(str(grant.public_id), "approve")
        )
        self.assertEqual(approved.status_code, 200, approved.content)
        self.assertEqual(self.roles("coordinator"), ["comp_manager", "event_lead"])

    def test_refusals_and_withdrawal(self):
        client = self.client_for("coordinator")
        for body, message in (
            ({"roles": ["org_owner"]}, "transfer"),
            ({"roles": ["comp_manager"]}, "already hold"),
        ):
            with self.subTest(body=body):
                response = self.send(client, "post", REQUESTS, body)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(message, response.json()["error"]["message"])
        self.assertEqual(
            self.send(self.client_for("individual"), "post", REQUESTS, {"roles": ["org_viewer"]}).status_code, 403
        )
        asked = self.send(client, "post", REQUESTS, {"roles": ["org_viewer"]}).json()
        other = self.send(self.client_for("viewer"), "post", request_url(asked["id"], "cancel"))
        self.assertEqual(other.status_code, 403)
        withdrawn = self.send(client, "post", request_url(asked["id"], "cancel"))
        self.assertEqual((withdrawn.status_code, withdrawn.json()["status"]), (200, "canceled"))
        elsewhere = self.send(self.golden.client("club_a"), "post", request_url(asked["id"], "cancel"))
        self.assertEqual(elsewhere.status_code, 404)


class OwnershipTransferTests(DelegationTestCase):
    def test_the_nominee_accepts_then_a_second_owner_approves(self):
        coordinator = self.membership("coordinator")
        url = member_url(coordinator, "transfer-ownership/")
        self.assertEqual(self.send(self.client_for("owner"), "post", url).json()["error"]["code"], "step_up_required")
        self.assertEqual(self.send(self.client_for("access_manager"), "post", url).status_code, 403)
        started = self.send(self.client_for("owner", step_up=True), "post", url)
        self.assertEqual((started.status_code, started.json()["status"]), (201, "awaiting_nominee"), started.content)
        request_id = started.json()["id"]

        early = self.send(self.client_for("second_owner", step_up=True), "post", request_url(request_id, "approve"))
        self.assertEqual(early.json()["error"]["code"], "nominee_pending")
        self.assertEqual(
            self.send(self.client_for("viewer"), "post", request_url(request_id, "accept")).status_code, 403
        )
        nominee = self.client_for("coordinator")
        self.assertTrue(nominee.get(SCREEN).json()["requests"][0]["can_accept"])
        accepted = self.send(nominee, "post", request_url(request_id, "accept"))
        self.assertEqual((accepted.status_code, accepted.json()["status"]), (200, "pending"))

        approved = self.send(self.client_for("second_owner", step_up=True), "post", request_url(request_id, "approve"))
        self.assertEqual((approved.status_code, approved.json()["status"]), (200, "approved"), approved.content)
        self.assertEqual(self.roles("coordinator"), ["comp_manager", "org_owner"])
        # The former owner held only ownership: they stay as a viewer.
        self.assertEqual(self.roles("owner"), ["org_viewer"])
        self.assertIn("Owner nominated Coordinator to own Riverside Invitational.", self.feed())

    def test_the_nominee_may_decline(self):
        started = self.send(
            self.client_for("owner", step_up=True), "post", member_url(self.membership("viewer"), "transfer-ownership/")
        ).json()
        declined = self.send(self.client_for("viewer"), "post", request_url(started["id"], "decline"))
        self.assertEqual((declined.status_code, declined.json()["status"]), (200, "declined"))
        self.assertEqual(self.roles("owner"), ["org_owner"])


class OwnerRulesTests(DelegationTestCase):
    def test_an_owner_removes_another_owner_but_never_the_last(self):
        removed = self.send(
            self.client_for("owner"), "post", member_url(self.membership("second_owner"), "remove/"), {"version": 1}
        )
        self.assertEqual(removed.status_code, 200, removed.content)
        with self.assertRaises(ApiError) as refused:
            services._ensure_other_owner(self.riverside, self.membership("owner"))
        self.assertEqual(refused.exception.code, "last_owner")

    def test_ownership_is_never_given_by_a_role_change(self):
        response = self.send(
            self.client_for("owner", step_up=True),
            "patch",
            member_url(self.membership("coordinator")),
            {"roles": ["comp_manager", "org_owner"], "version": 1},
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("transfer", response.json()["error"]["message"])
