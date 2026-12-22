"""Upgrading to Doc 08's roles (organizations 0007, access 0004 and 0005; D-058, D-062).

Every member keeps exactly the access they had, except the two changes D-058 makes on
purpose: a coordinator no longer reviews readiness (READINESS_REVIEWER does), and a venue
manager, now also a readiness reviewer, holds the organizer-side readiness permissions
(still scoped to records their organization owns). The P5.3 lifecycle permissions, added after
the starting point, arrive with the new roles (access 0006).
"""

from datetime import timedelta
from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

BEFORE = [("access", "0004_doc08_roles"), ("organizations", "0006_membership_roles")]
# Added after BEFORE by P5.3 (competitions 0009) and put on Doc 08's roles by access 0006:
# COMP_MANAGER moves statuses, EVENT_LEAD runs the event (D-057).
LIFECYCLE = {"competition.manage_status", "event.manage_status", "event.run"}

# Old role -> (new roles, primary first; permissions gained; permissions lost).
EXPECTED = {
    "competition_director": (
        ["comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"],
        LIFECYCLE,
        set(),
    ),
    "organizer_coordinator": (["comp_manager"], LIFECYCLE - {"event.run"}, {"readiness.review"}),
    "officials_coordinator": (["event_participant"], set(), set()),
    "organization_access_manager": (["access_admin"], set(), set()),
    "venue_manager": (["venue_lead", "readiness_reviewer"], {"readiness.view", "readiness.review"}, set()),
    "venue_staff": (["venue_contributor"], set(), set()),
    "club_coordinator": (["team_coordinator"], set(), set()),
}
KIND = {
    "competition_director": "organizer",
    "organizer_coordinator": "organizer",
    "officials_coordinator": "organizer",
    "organization_access_manager": "organizer",
    "venue_manager": "venue",
    "venue_staff": "venue",
    "club_coordinator": "club",
}


class RoleCatalogueMigrationTests(TransactionTestCase):
    serialized_rollback = True

    def setUp(self):
        self.addCleanup(lambda: self.migrate(self.latest()))

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def latest(self):
        return MigrationExecutor(connection).loader.graph.leaf_nodes()

    @staticmethod
    def permissions(apps, codes):
        RolePermission = apps.get_model("access", "RolePermission")
        return set(RolePermission.objects.filter(role__code__in=codes).values_list("permission__code", flat=True))

    def test_every_member_moves_to_doc08_roles_and_keeps_their_access(self):
        old = self.migrate(BEFORE)
        User = old.get_model("accounts", "User")
        Organization = old.get_model("organizations", "Organization")
        Membership = old.get_model("organizations", "Membership")
        Invitation = old.get_model("organizations", "Invitation")
        now = timezone.now()
        orgs = {
            kind: Organization.objects.create(
                name=f"{kind} org", kind=kind, status="active", verified_at=now, public_id=uuid4()
            )
            for kind in ("organizer", "venue", "club")
        }
        before = {}
        for code, kind in KIND.items():
            user = User.objects.create(email=f"{code}@example.com", password="x", public_id=uuid4())
            membership = Membership.objects.create(user=user, organization=orgs[kind], role_id=code, public_id=uuid4())
            before[membership.pk] = (code, self.permissions(old, [code]))
        # A second, later access manager of the organizer does not become an owner.
        late = User.objects.create(email="late@example.com", password="x", public_id=uuid4())
        later = Membership.objects.create(
            user=late, organization=orgs["organizer"], role_id="organization_access_manager", public_id=uuid4()
        )
        pending = Invitation.objects.create(
            organization=orgs["venue"],
            email="new@example.com",
            role_id="venue_staff",
            token_hash="a" * 64,
            expires_at=now + timedelta(days=7),
            public_id=uuid4(),
        )

        new = self.migrate(self.latest())
        NewMembership = new.get_model("organizations", "Membership")
        MembershipRole = new.get_model("organizations", "MembershipRole")
        for pk, (code, old_permissions) in before.items():
            with self.subTest(role=code):
                membership = NewMembership.objects.get(pk=pk)
                roles = list(
                    MembershipRole.objects.filter(membership_id=pk).order_by("pk").values_list("role_id", flat=True)
                )
                expected_roles, gained, lost = EXPECTED[code]
                if code == "organization_access_manager":
                    expected_roles = [*expected_roles, "org_owner"]
                self.assertEqual(roles, expected_roles)
                self.assertEqual(membership.role_id, expected_roles[0])
                self.assertEqual(membership.version, 2)
                self.assertEqual(self.permissions(new, roles), (old_permissions | gained) - lost)

        later_roles = MembershipRole.objects.filter(membership_id=later.pk).values_list("role_id", flat=True)
        self.assertEqual(list(later_roles), ["access_admin"])
        self.assertEqual(
            new.get_model("organizations", "Invitation").objects.get(pk=pending.pk).role_id, "venue_contributor"
        )

        Role = new.get_model("access", "Role")
        retired = Role.objects.filter(code__in=EXPECTED)
        self.assertEqual(retired.count(), 7)
        self.assertFalse(retired.filter(is_assignable=True).exists())
        self.assertEqual(self.permissions(new, list(EXPECTED)), set())

    def test_the_upgrade_can_be_reversed(self):
        old = self.migrate(BEFORE)
        User = old.get_model("accounts", "User")
        Organization = old.get_model("organizations", "Organization")
        Membership = old.get_model("organizations", "Membership")
        club = Organization.objects.create(
            name="Club", kind="club", status="active", verified_at=timezone.now(), public_id=uuid4()
        )
        user = User.objects.create(email="c@example.com", password="x", public_id=uuid4())
        membership = Membership.objects.create(
            user=user, organization=club, role_id="club_coordinator", public_id=uuid4()
        )

        self.migrate(self.latest())
        back = self.migrate(BEFORE)
        self.assertEqual(
            back.get_model("organizations", "Membership").objects.get(pk=membership.pk).role_id, "club_coordinator"
        )
        self.assertTrue(back.get_model("access", "Role").objects.get(code="club_coordinator").is_assignable)
        self.assertEqual(
            self.permissions(back, ["club_coordinator"]),
            {"activity.view", "audit.view", "membership.view", "organization.view"},
        )
