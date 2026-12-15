"""P12.16: Team & Access on the golden event: the screen, invitations, role changes, removals (D-053)."""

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
OFFERED_TO_ORGANIZERS = ["competition_director", "officials_coordinator", "organizer_coordinator"]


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
        payload = {"email": "newcomer@golden.test", "role": "organizer_coordinator", **body}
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
        self.assertEqual(body["summary"], {"members": 5, "pending_invitations": 0, "reviews_due": None, "groups": 5})
        self.assertEqual(body["requests"], [])
        self.assertEqual(body["assignable_roles"], [])
        rows = {row["email"]: row for row in body["members"]}
        self.assertEqual(len(rows), 5)
        director = rows["director@golden.test"]
        self.assertEqual(director["role"], {"code": "competition_director", "name": "Competition director"})
        self.assertEqual((director["status"], director["kind"], director["is_you"]), ("active", "member", True))
        self.assertEqual(director["version"], 1)
        self.assertFalse(any(row["manageable"] for row in body["members"]))
        groups = {group["id"]: group["members"] for group in body["groups"]}
        # Offered roles (organizer kinds and any kind), plus the legacy role a member still holds.
        self.assertEqual(
            groups,
            {
                "competition_director": 1,
                "organizer_coordinator": 1,
                "officials_coordinator": 1,
                "organization_access_manager": 1,
                "coach": 1,
            },
        )

    def test_an_access_manager_may_give_roles_that_do_not_manage_access(self):
        body = self.golden.client("access_manager").get(SCREEN).json()
        self.assertEqual(sorted(role["code"] for role in body["assignable_roles"]), OFFERED_TO_ORGANIZERS)
        manageable = {row["email"]: row["manageable"] for row in body["members"]}
        self.assertFalse(manageable["access_manager@golden.test"])  # their own access
        self.assertTrue(manageable["director@golden.test"])
        self.assertTrue(manageable["legacy@golden.test"])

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
                "role": "organizer_coordinator",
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
        self.assertIn("An invitation to join Riverside Invitational as Organizer coordinator was sent.", self.feed())

    def test_the_invited_person_joins_with_the_role(self):
        self.invite()
        token = re.search(r"#token=([\w-]+)", str(mail.outbox[-1].body)).group(1)  # type: ignore[union-attr]
        newcomer = User.objects.create_user("newcomer@golden.test", PASSWORD, full_name="Nia Newcomer")
        membership = services.accept_invitation(token=token, user=newcomer)
        self.assertEqual(membership.role_id, "organizer_coordinator")
        rows = self.golden.client("director").get(SCREEN).json()["members"]
        self.assertIn(("newcomer@golden.test", "active"), [(row["email"], row["status"]) for row in rows])

    def test_refusals(self):
        cases = [
            ({"role": "organization_access_manager"}, 400, "validation_error"),  # manages access: Zoiko only
            ({"role": "venue_manager"}, 400, "validation_error"),  # not offered to organizers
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
            INVITE, {"email": "x@golden.test", "role": "organizer_coordinator"}, format="json"
        )
        self.assertEqual(no_key.json()["error"]["code"], "idempotency_key_required")
        self.assertFalse(Invitation.objects.exists())

    def test_a_retried_submission_sends_one_invitation(self):
        payload = {"email": "newcomer@golden.test", "role": "organizer_coordinator"}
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
            organization=self.golden.organizations["club_a"], email="x@golden.test", role="club_coordinator"
        )
        self.assertEqual(
            self.send("access_manager", "post", f"/api/v1/invitations/{other.public_id}/revoke/").status_code, 404
        )


class MemberChangeTests(TeamTestCase):
    def test_change_a_role(self):
        coordinator = self.membership("coordinator")
        self.assertTrue(self.golden.client("coordinator").get("/api/v1/competitions/").status_code == 200)
        response = self.send(
            "access_manager", "patch", member_url(coordinator), {"role": "officials_coordinator", "version": 1}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()["role"], response.json()["version"]), ("officials_coordinator", 2))
        # Applies from the member's next request: officials coordinators can't see competitions.
        self.assertEqual(self.golden.client("coordinator").get("/api/v1/competitions/").status_code, 403)
        self.assertIn("Coordinator is now Officials coordinator in Riverside Invitational.", self.feed())

        stale = self.send(
            "access_manager", "patch", member_url(coordinator), {"role": "competition_director", "version": 1}
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["error"]["current_version"], 2)

    def test_role_change_refusals(self):
        manager = self.membership("access_manager")
        director = self.membership("director")
        other_manager = User.objects.create_user("second@golden.test", PASSWORD, full_name="Second Manager")
        second = services.grant_membership(
            user=other_manager, organization=self.riverside, role="organization_access_manager"
        )
        club_member = Membership.objects.get(user=self.golden.users["club_a"])
        cases = [
            ("access_manager", member_url(manager), {"role": "competition_director", "version": 1}, 403, "own_access"),
            (
                "access_manager",
                member_url(second),
                {"role": "competition_director", "version": 1},
                403,
                "protected_member",
            ),
            (
                "access_manager",
                member_url(director),
                {"role": "organization_access_manager", "version": 1},
                400,
                "validation_error",
            ),
            (
                "access_manager",
                member_url(club_member),
                {"role": "competition_director", "version": 1},
                404,
                "not_found",
            ),
            (
                "director",
                member_url(self.membership("coordinator")),
                {"role": "competition_director", "version": 1},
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
        services.grant_membership(user=user, organization=self.riverside, role="officials_coordinator")
        self.assertEqual(self.membership("officials").version, 3)
