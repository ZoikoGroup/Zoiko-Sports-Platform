"""Team & Access on the golden event: the screen, invitations, role changes, removals (P12.16), under
the delegation rules of D-058 (P12.3). Privileged grants, access requests and ownership transfers:
test_delegation.py."""

import re
from uuid import uuid4

from django.core import mail
from django.test import TestCase

from access.tests.golden import PASSWORD, Golden, build_golden
from accounts.models import User
from activity.models import ActivityEntry
from organizations import services
from organizations.models import Invitation, Membership, Organization
from outbox.worker import deliver_due

SCREEN = "/api/v1/organizer/team-access/"
INVITE = "/api/v1/invitations/"
# The Doc 08 roles an access administrator may give an organizer's members (D-058).
ADMIN_GIVES_ORGANIZERS = ["comp_manager", "event_participant", "org_viewer"]


def member_url(membership: Membership, action: str = "") -> str:
    return f"/api/v1/memberships/{membership.public_id}/{action}"


class TeamTestCase(TestCase):
    golden: Golden
    riverside: Organization

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.riverside = cls.golden.organizations["riverside"]

    def membership(self, actor: str) -> Membership:
        return Membership.objects.get(user=self.golden.users[actor], organization=self.riverside)

    def send(self, actor: str, method: str, url: str, body: dict | None = None, key: str | None = None):
        client = self.golden.client(actor)
        return getattr(client, method)(url, body or {}, format="json", HTTP_IDEMPOTENCY_KEY=key or str(uuid4()))

    def invite(self, actor: str = "access_manager", **body):
        payload = {"email": "newcomer@golden.test", "role": "comp_manager", **body}
        with self.captureOnCommitCallbacks(execute=True):
            return self.send(actor, "post", INVITE, payload)

    def feed(self) -> list[str]:
        deliver_due()
        return list(
            ActivityEntry.objects.filter(organization_id=self.riverside.public_id)
            .order_by("-occurred_at", "-id")
            .values_list("summary", flat=True)
        )


class TeamScreenTests(TeamTestCase):
    def test_a_viewer_sees_the_team_but_can_change_nothing(self):
        response = self.golden.client("director").get(SCREEN)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["organization"], "Riverside Invitational")
        self.assertEqual(body["summary"], {"members": 8, "pending_invitations": 0, "reviews_due": 0, "groups": 9})
        self.assertEqual(body["requests"], [])
        self.assertEqual(body["assignable_roles"], [])
        rows = {row["email"]: row for row in body["members"]}
        self.assertEqual(len(rows), 8)
        director = rows["director@golden.test"]
        self.assertEqual(director["role"], {"code": "comp_manager", "name": "Competition manager"})
        # A member may hold several roles (D-058), primary first.
        self.assertEqual(
            [role["code"] for role in director["roles"]],
            ["comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"],
        )
        self.assertEqual((director["status"], director["kind"], director["is_you"]), ("active", "member", True))
        self.assertEqual(director["version"], 1)
        self.assertFalse(any(row["manageable"] for row in body["members"]))
        groups = {group["id"]: group["members"] for group in body["groups"]}
        # Offered roles (organizer kinds and any kind), each counting every member who holds it,
        # plus the legacy role a member still holds.
        self.assertEqual(
            groups,
            {
                "access_admin": 1,
                "comp_manager": 2,
                "event_lead": 1,
                "event_participant": 1,
                "org_owner": 1,
                "org_viewer": 1,
                "readiness_reviewer": 2,
                "schedule_reviewer": 1,
                "coach": 1,
            },
        )

    def test_an_access_manager_gives_only_the_roles_it_may_delegate(self):
        body = self.golden.client("access_manager").get(SCREEN).json()
        self.assertEqual(sorted(role["code"] for role in body["assignable_roles"]), ADMIN_GIVES_ORGANIZERS)
        self.assertFalse(any(role["privileged"] for role in body["assignable_roles"]))
        manageable = {row["email"]: row["manageable"] for row in body["members"]}
        self.assertFalse(manageable["access_manager@golden.test"])  # their own access
        # Members holding a role it can't give stay with the owners (D-058).
        self.assertFalse(manageable["owner@golden.test"])
        self.assertFalse(manageable["director@golden.test"])
        self.assertFalse(manageable["reviewer@golden.test"])
        self.assertFalse(manageable["legacy@golden.test"])
        self.assertTrue(manageable["coordinator@golden.test"])
        self.assertTrue(manageable["viewer@golden.test"])
        self.assertTrue(manageable["officials@golden.test"])

    def test_an_owner_gives_every_offered_role_but_ownership(self):
        body = self.golden.client("owner").get(SCREEN).json()
        roles = {role["code"]: role["privileged"] for role in body["assignable_roles"]}
        self.assertEqual(
            roles,
            {
                "access_admin": True,
                "comp_manager": False,
                "event_lead": True,
                "event_participant": False,
                "org_viewer": False,
                "readiness_reviewer": True,
                "schedule_reviewer": True,
            },
        )
        manageable = {row["email"]: row["manageable"] for row in body["members"]}
        self.assertFalse(manageable["owner@golden.test"])
        self.assertTrue(manageable["director@golden.test"])
        self.assertTrue(manageable["access_manager@golden.test"])

    def test_who_may_read_it(self):
        self.assertEqual(self.golden.client("venue_staff").get(SCREEN).status_code, 403)
        self.assertEqual(self.golden.client("officials").get(SCREEN).status_code, 403)
        club = self.golden.client("club_a").get(SCREEN).json()
        self.assertEqual({row["email"] for row in club["members"]}, {"club_a@golden.test", "undecided@golden.test"})


class InvitationTests(TeamTestCase):
    def test_invite_email_screen_and_feed(self):
        response = self.invite(name="Nia Newcomer", message="Welcome aboard!")
        self.assertEqual(response.status_code, 201, response.content)
        entry = response.json()
        self.assertEqual(
            {k: entry[k] for k in ("kind", "name", "email", "role", "status", "version")},
            {
                "kind": "invitation",
                "name": "Nia Newcomer",
                "email": "newcomer@golden.test",
                "role": "comp_manager",
                "status": "invited",
                "version": None,
            },
        )
        self.assertEqual(len(mail.outbox), 1)
        body = str(mail.outbox[0].body)
        self.assertIn("Hello Nia Newcomer,", body)
        self.assertIn("Access Manager added a note:\n\nWelcome aboard!", body)
        self.assertNotIn("Welcome aboard", str(Invitation.objects.get().__dict__))

        screen = self.golden.client("access_manager").get(SCREEN).json()
        self.assertEqual(screen["summary"]["pending_invitations"], 1)
        invited = screen["members"][-1]
        self.assertEqual((invited["id"], invited["status"], invited["manageable"]), (entry["id"], "invited", True))
        self.assertIn("An invitation to join Riverside Invitational as Competition manager was sent.", self.feed())

    def test_the_invited_person_joins_with_the_role(self):
        self.invite()
        token = re.search(r"#token=([\w-]+)", str(mail.outbox[-1].body)).group(1)  # type: ignore[union-attr]
        newcomer = User.objects.create_user("newcomer@golden.test", PASSWORD, full_name="Nia Newcomer")
        membership = services.accept_invitation(token=token, user=newcomer)
        self.assertEqual(membership.role_id, "comp_manager")
        rows = self.golden.client("director").get(SCREEN).json()["members"]
        self.assertIn(("newcomer@golden.test", "active"), [(row["email"], row["status"]) for row in rows])

    def test_refusals(self):
        cases = [
            ({"role": "access_admin"}, 400, "validation_error"),  # an access administrator can't give it
            ({"role": "org_owner"}, 400, "validation_error"),  # ownership moves only by a transfer
            ({"role": "venue_lead"}, 400, "validation_error"),  # not offered to organizers
            ({"email": "not-an-address"}, 400, "validation_error"),
            ({"email": "Director@golden.test"}, 409, "already_member"),
        ]
        for body, status_code, code in cases:
            with self.subTest(body=body):
                response = self.invite(**body)
                self.assertEqual(response.status_code, status_code, response.content)
                self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(self.invite(actor="director").status_code, 403)
        no_key = self.golden.client("access_manager").post(
            INVITE, {"email": "x@golden.test", "role": "comp_manager"}, format="json"
        )
        self.assertEqual(no_key.json()["error"]["code"], "idempotency_key_required")
        self.assertFalse(Invitation.objects.exists())

    def test_a_retried_submission_sends_one_invitation(self):
        payload = {"email": "newcomer@golden.test", "role": "comp_manager"}
        first = self.send("access_manager", "post", INVITE, payload, key="invite-1")
        again = self.send("access_manager", "post", INVITE, payload, key="invite-1")
        self.assertEqual(first.json(), again.json())
        self.assertEqual(Invitation.objects.count(), 1)

    def test_withdraw(self):
        invitation_id = self.invite().json()["id"]
        url = f"/api/v1/invitations/{invitation_id}/revoke/"
        self.assertEqual(self.send("director", "post", url).status_code, 403)
        self.assertEqual(self.send("access_manager", "post", url).status_code, 204)
        self.assertEqual(Invitation.objects.get().status, Invitation.Status.REVOKED)
        self.assertEqual(self.send("access_manager", "post", url).status_code, 404)  # no longer pending
        self.assertEqual(self.golden.client("access_manager").get(SCREEN).json()["summary"]["pending_invitations"], 0)
        # Another organization's invitation is not found.
        other, _ = services.create_invitation(
            organization=self.golden.organizations["club_a"], email="x@golden.test", role="team_coordinator"
        )
        self.assertEqual(
            self.send("access_manager", "post", f"/api/v1/invitations/{other.public_id}/revoke/").status_code, 404
        )


class MemberChangeTests(TeamTestCase):
    def test_change_a_role(self):
        coordinator = self.membership("coordinator")
        self.assertTrue(self.golden.client("coordinator").get("/api/v1/competitions/").status_code == 200)
        response = self.send(
            "access_manager", "patch", member_url(coordinator), {"role": "event_participant", "version": 1}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()["role"], response.json()["version"]), ("event_participant", 2))
        # Applies from the member's next request: officials coordinators can't see competitions.
        self.assertEqual(self.golden.client("coordinator").get("/api/v1/competitions/").status_code, 403)
        self.assertIn("Coordinator is now Event participant in Riverside Invitational.", self.feed())

        stale = self.send("access_manager", "patch", member_url(coordinator), {"role": "comp_manager", "version": 1})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["error"]["current_version"], 2)

    def test_role_change_refusals(self):
        manager = self.membership("access_manager")
        director = self.membership("director")
        other_manager = User.objects.create_user("second@golden.test", PASSWORD, full_name="Second Manager")
        second = services.grant_membership(user=other_manager, organization=self.riverside, role="access_admin")
        club_member = Membership.objects.get(user=self.golden.users["club_a"])
        cases = [
            ("access_manager", member_url(manager), {"role": "comp_manager", "version": 1}, 403, "own_access"),
            (
                "access_manager",
                member_url(second),
                {"role": "comp_manager", "version": 1},
                403,
                "protected_member",
            ),
            (
                "access_manager",
                member_url(director),
                {"role": "comp_manager", "version": 1},
                403,
                "protected_member",
            ),
            (
                "access_manager",
                member_url(self.membership("coordinator")),
                {"role": "access_admin", "version": 1},
                400,
                "validation_error",
            ),
            (
                "access_manager",
                member_url(club_member),
                {"role": "comp_manager", "version": 1},
                404,
                "not_found",
            ),
            (
                "director",
                member_url(self.membership("coordinator")),
                {"role": "comp_manager", "version": 1},
                403,
                "permission_denied",
            ),
        ]
        for actor, url, body, status_code, code in cases:
            with self.subTest(code=code):
                response = self.send(actor, "patch", url, body)
                self.assertEqual(response.status_code, status_code, response.content)
                self.assertEqual(response.json()["error"]["code"], code)

    def test_remove_access(self):
        coordinator = self.membership("coordinator")
        client = self.golden.client("coordinator")
        response = self.send("access_manager", "post", member_url(coordinator, "remove/"), {"version": 1})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()["status"], response.json()["version"]), ("revoked", 2))
        # The member's very next request no longer has the workspace.
        self.assertEqual(client.get("/api/v1/competitions/").status_code, 403)
        emails = [row["email"] for row in self.golden.client("director").get(SCREEN).json()["members"]]
        self.assertNotIn("coordinator@golden.test", emails)
        again = self.send("access_manager", "post", member_url(coordinator, "remove/"), {"version": 2})
        self.assertEqual(again.status_code, 404)
        self.assertIn("Coordinator was removed from Riverside Invitational.", self.feed())

    def test_every_change_raises_the_version(self):
        user = self.golden.users["officials"]
        services.set_membership_status(user=user, organization=self.riverside, status_value="suspended")
        services.grant_membership(user=user, organization=self.riverside, role="event_participant")
        self.assertEqual(self.membership("officials").version, 3)
