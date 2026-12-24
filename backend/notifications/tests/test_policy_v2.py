"""P7.5 part 1: D-059's triggers (policy D-059.2) for Team & Access and competition events.

Built on the golden event with a second owner at Riverside Invitational, so privileged grants
and ownership transfers have someone to decide them (D-058).
"""

from uuid import uuid4

from django.test import override_settings
from django.utils import timezone

from access.selectors import roles_granting
from access.tests.golden import PASSWORD
from accounts.models import User
from competitions import services as competitions
from notifications import services
from notifications.models import EmailDelivery, Notice, Recipient
from notifications.rules import POLICY_V2
from organizations import services as org_services
from organizations.models import AccessRequest, Membership, Organization
from organizations.selectors import members_with_roles
from outbox.models import OutboxEvent
from outbox.services import DeliveredEvent, replay
from outbox.worker import deliver_due

from .test_notifications import NotificationTestCase, people


class PolicyTestCase(NotificationTestCase):
    riverside: Organization

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.riverside = cls.golden.organizations["riverside"]
        second = User.objects.create_user("second_owner@golden.test", PASSWORD, full_name="Second Owner")
        org_services.grant_membership(user=second, organization=cls.riverside, role="org_owner")
        cls.golden.users["second_owner"] = second
        cls.golden.acting["second_owner"] = "riverside"

    def user(self, actor: str) -> User:
        return self.golden.users[actor]

    def membership(self, actor: str) -> Membership:
        return Membership.objects.get(user=self.user(actor), organization=self.riverside)

    def notices(self, rule: str) -> list[Notice]:
        return list(Notice.objects.filter(rule=rule).order_by("pk"))

    def give(self, actor: str, roles: list[str], *, by: str = "owner") -> AccessRequest:
        membership = self.membership(actor)
        result = org_services.change_member_role(
            organization=self.riverside,
            membership_id=membership.public_id,
            role=roles,
            version=membership.version,
            actor=self.user(by),
            stepped_up=True,
        )
        assert isinstance(result, AccessRequest)
        deliver_due()
        return result

    def ask(self, actor: str, roles: list[str]) -> AccessRequest:
        request = org_services.request_access(organization=self.riverside, actor=self.user(actor), roles=roles)
        deliver_due()
        return request


class ApprovalTests(PolicyTestCase):
    def test_a_privileged_grant_tells_only_the_other_owner(self):
        request = self.give("coordinator", ["comp_manager", "event_lead"])
        notice = self.notices("access.approval_needed")[0]
        self.assertEqual(people(notice), {"second_owner"})  # never the owner who asked, nor the admin
        self.assertEqual(notice.title, "Approval needed: roles for Coordinator")
        self.assertEqual(
            notice.body,
            "Owner gave Coordinator Competition manager and Event lead. Approve or decline it in Team & Access.",
        )
        self.assertEqual(
            (notice.priority, notice.policy_version, notice.target_type, notice.target_id),
            ("normal", POLICY_V2, "access_request", str(request.public_id)),
        )
        self.assertEqual(set(notice.recipients.values_list("permission", flat=True)), {"membership.manage"})

    def test_the_decision_retracts_the_ask_and_tells_whoever_asked(self):
        request = self.give("coordinator", ["comp_manager", "event_lead"])
        org_services.approve_request(
            organization=self.riverside, request_id=request.public_id, actor=self.user("second_owner"), stepped_up=True
        )
        deliver_due()
        self.assertEqual(self.notices("access.approval_needed")[0].state, "retracted")
        decided = self.notices("access.request_decided")[0]
        self.assertEqual(people(decided), {"owner"})  # not the second owner, who decided
        self.assertEqual(decided.title, "The role change for Coordinator was approved")
        self.assertEqual(decided.body, "Second Owner approved it.")
        # A retracted notice no longer counts as unread.
        badges = self.golden.client("second_owner").get("/api/v1/me/badges/").json()
        self.assertEqual(badges["notifications"]["unread"], 0)

    def test_with_no_other_owner_the_ask_stays_visible_as_unreached(self):
        org_services.set_membership_status(
            user=self.user("second_owner"), organization=self.riverside, status_value="suspended"
        )
        deliver_due()
        self.give("coordinator", ["comp_manager", "event_lead"])
        notice = self.notices("access.approval_needed")[0]
        self.assertEqual(list(notice.recipients.values_list("user", flat=True)), [None])  # Security decides


class RoleRequestTests(PolicyTestCase):
    def test_a_role_request_tells_everyone_who_may_decide_it(self):
        self.ask("coordinator", ["org_viewer"])
        notice = self.notices("access.role_requested")[0]
        self.assertEqual(people(notice), {"owner", "second_owner", "access_manager"})
        self.assertEqual(notice.title, "Role request from Coordinator")
        self.assertEqual(
            notice.body,
            "Coordinator asked for Organization viewer. Approve or decline it in Team & Access within 72 hours.",
        )

    def test_a_privileged_role_request_skips_the_access_administrator(self):
        self.ask("coordinator", ["event_lead"])
        self.assertEqual(people(self.notices("access.role_requested")[0]), {"owner", "second_owner"})

    def test_withdrawing_retracts_the_ask_and_tells_nobody(self):
        request = self.ask("coordinator", ["org_viewer"])
        org_services.cancel_request(
            organization=self.riverside, request_id=request.public_id, actor=self.user("coordinator")
        )
        deliver_due()
        self.assertEqual(self.notices("access.role_requested")[0].state, "retracted")
        self.assertEqual(self.notices("access.request_decided"), [])

    def test_a_decline_tells_the_member_who_asked(self):
        request = self.ask("coordinator", ["org_viewer"])
        org_services.decline_request(
            organization=self.riverside, request_id=request.public_id, actor=self.user("access_manager"), note="Not now"
        )
        deliver_due()
        decided = self.notices("access.request_decided")[0]
        self.assertEqual(people(decided), {"coordinator"})
        self.assertEqual(decided.title, "Your role request was declined")
        self.assertNotIn("Not now", decided.body)  # the decider's note stays in Team & Access

    def test_a_replayed_event_makes_no_second_notice(self):
        self.ask("coordinator", ["org_viewer"])
        event = OutboxEvent.objects.get(type="access_request.created")
        self.assertEqual(replay(include_done=True, consumer=services.CONSUMER, event_id=event.event_id), 1)
        deliver_due()
        self.assertEqual(len(self.notices("access.role_requested")), 1)

    def test_losing_the_permission_hides_the_ask(self):
        self.ask("coordinator", ["org_viewer"])
        manager = self.membership("access_manager")
        org_services.change_member_role(
            organization=self.riverside,
            membership_id=manager.public_id,
            role=["org_viewer"],
            version=manager.version,
            actor=self.user("owner"),
            stepped_up=True,
        )
        deliver_due()
        listed = self.golden.client("access_manager").get("/api/v1/me/notifications/").json()["results"]
        self.assertNotIn("access.role_requested", [n["kind"] for n in listed])


class OwnershipTests(PolicyTestCase):
    def nominate(self) -> AccessRequest:
        request = org_services.start_ownership_transfer(
            organization=self.riverside,
            membership_id=self.membership("viewer").public_id,
            actor=self.user("owner"),
            stepped_up=True,
        )
        deliver_due()
        return request

    def test_the_nominee_alone_hears_of_the_nomination(self):
        self.nominate()
        notice = self.notices("access.ownership_nominated")[0]
        self.assertEqual(people(notice), {"viewer"})
        self.assertEqual(notice.title, "You're nominated as owner of Riverside Invitational")

    def test_accepting_moves_the_ask_to_the_second_owner(self):
        request = self.nominate()
        org_services.accept_ownership(
            organization=self.riverside, request_id=request.public_id, actor=self.user("viewer")
        )
        deliver_due()
        self.assertEqual(self.notices("access.ownership_nominated")[0].state, "retracted")
        self.assertEqual(people(self.notices("access.transfer_approval_needed")[0]), {"second_owner"})
        accepted = self.notices("access.nomination_accepted")[0]
        self.assertEqual((people(accepted), accepted.title), ({"owner"}, "Viewer accepted ownership"))

        org_services.decline_request(
            organization=self.riverside, request_id=request.public_id, actor=self.user("second_owner")
        )
        deliver_due()
        self.assertEqual(self.notices("access.transfer_approval_needed")[0].state, "retracted")
        decided = self.notices("access.request_decided")[0]
        self.assertEqual(people(decided), {"owner", "viewer"})
        self.assertEqual(decided.title, "The ownership transfer to Viewer was declined")


class CompetitionTests(PolicyTestCase):
    def competition_people(self) -> set[str]:
        ids = set(members_with_roles(self.riverside.public_id, roles_granting("competition.view")))
        return {u.email.split("@")[0] for u in User.objects.filter(pk__in=ids)}

    def delivered(self, event_type: str, **payload) -> DeliveredEvent:
        competition = self.ready.competition
        return DeliveredEvent(
            id=uuid4(),
            type=event_type,
            version=1,
            payload={
                "competition_id": str(competition.public_id),
                "organization_id": str(self.riverside.public_id),
                **payload,
            },
            aggregate_type="competition",
            aggregate_id=str(competition.public_id),
            aggregate_version=None,
            organization_id=self.riverside.public_id,
            occurred_at=timezone.now(),
            request_id="",
        )

    def test_activation_is_information_for_the_organizer(self):
        services.handle(self.delivered("competition.activated", start_date="2027-01-01", end_date="2027-01-31"))
        notice = self.notices("competition.activated")[0]
        self.assertEqual(people(notice), self.competition_people())
        self.assertIn("coordinator", people(notice))
        self.assertEqual(notice.title, "Competition active: Opening Round Cup")
        self.assertEqual(
            (notice.priority, notice.target_type, notice.target_id),
            ("info", "competition", str(self.ready.competition.public_id)),
        )

    @override_settings(NOTIFICATIONS_EMAIL_ENABLED=True)
    def test_an_event_canceled_tells_its_venue_with_high_priority(self):
        event = self.ready.event
        event.refresh_from_db()
        competitions.cancel_event(event=event, version=event.version, reason="Pitch flooded")
        deliver_due()
        venue = self.notices("event.canceled_at_venue")[0]
        self.assertEqual(str(venue.organization_id), str(self.golden.organizations["northfield"].public_id))
        self.assertEqual(people(venue), {"venue_lead", "venue_staff"})
        self.assertEqual(venue.priority, "high")
        self.assertEqual(
            venue.body,
            "Riverside Invitational canceled Opening Round (Opening Round Cup). It will not take place at your venue.",
        )
        self.assertNotIn("flooded", venue.body)  # the reason stays on the event
        organizer = self.notices("event.canceled")[0]
        self.assertEqual((organizer.priority, people(organizer)), ("info", self.competition_people()))
        # Only the venue's high-priority notice is copied by email.
        emailed = set(EmailDelivery.objects.values_list("recipient__notice__rule", flat=True))
        self.assertEqual(emailed, {"event.canceled_at_venue"})

    def test_a_competition_canceled_is_told_once_to_the_organizer(self):
        competition = self.ready.competition
        competition.refresh_from_db()
        competitions.cancel_competition(
            competition=competition, version=competition.version, reason="Funding", open_events=1
        )
        deliver_due()
        self.assertEqual(self.notices("event.canceled"), [])  # the competition's notice says it
        canceled = self.notices("competition.canceled")[0]
        self.assertEqual(canceled.body, "1 event that had not started was canceled with it.")
        self.assertEqual(len(self.notices("event.canceled_at_venue")), 1)  # the venue still hears of its event

    def test_access_notices_are_never_emailed(self):
        with override_settings(NOTIFICATIONS_EMAIL_ENABLED=True):
            self.ask("coordinator", ["org_viewer"])
        self.assertFalse(EmailDelivery.objects.exists())
        self.assertTrue(Recipient.objects.filter(notice__rule="access.role_requested").exists())
