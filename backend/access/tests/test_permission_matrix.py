"""P3.8: every role against every API endpoint, on the golden event, including denials.

MATRIX lists the access rule of every API route. The first test fails as soon as
someone adds an endpoint without listing it here, so no endpoint ships untested.
Rules:
- "public": anyone, signed in or not, is let through (never 401/403);
- "signed_in": any signed-in person; anonymous callers are refused;
- "context": a signed-in person acting in a workspace (403 context_required without one);
- "member": a signed-in person acting for an organization, any role (403 context_required without
  a context, permission_denied in the Individual workspace);
- a permission code: an organization workspace whose role grants it (403 otherwise).
"""

from django.test import TestCase

from outbox.worker import deliver_due
from platform_core.checks import iter_routes

from .golden import ACTORS, Golden, build_golden

MATRIX: dict[str, list[tuple[str, str]]] = {
    "api/v1/auth/csrf/": [("get", "public")],
    "api/v1/auth/config/": [("get", "public")],
    "api/v1/auth/session/": [("get", "public")],
    "api/v1/auth/login/": [("post", "public")],
    "api/v1/auth/logout/": [("post", "public")],
    "api/v1/auth/register/": [("post", "public")],
    "api/v1/auth/verify-email/": [("post", "public")],
    "api/v1/auth/verify-email/resend/": [("post", "public")],
    "api/v1/auth/password-reset/": [("post", "public")],
    "api/v1/auth/password-reset/confirm/": [("post", "public")],
    "api/v1/auth/providers/<str:provider>/start/": [("post", "public")],
    "api/v1/me/": [("get", "signed_in")],
    "api/v1/me/contexts/": [("get", "signed_in")],
    "api/v1/me/context/": [("get", "context"), ("put", "signed_in")],
    "api/v1/me/step-up/": [("post", "signed_in")],
    # Notifications (P7): your own, in the workspace you act in; scoped per row, not by a permission.
    "api/v1/me/notifications/": [("get", "context")],
    "api/v1/me/notifications/read-all/": [("post", "context")],
    "api/v1/me/notifications/<uuid:notification_id>/": [("get", "context")],
    "api/v1/me/notifications/<uuid:notification_id>/read/": [("post", "context")],
    "api/v1/me/notifications/<uuid:notification_id>/unread/": [("post", "context")],
    "api/v1/me/notifications/<uuid:notification_id>/acknowledge/": [("post", "context")],
    "api/v1/me/badges/": [("get", "context")],
    # Preferences are the person's own, in every workspace (P7.5 part 2).
    "api/v1/me/notification-preferences/": [("get", "signed_in"), ("put", "signed_in")],
    "api/v1/invitations/preview/": [("post", "public")],
    "api/v1/invitations/accept/": [("post", "signed_in")],
    "api/v1/invitations/": [("post", "invitation.manage")],
    "api/v1/invitations/<uuid:invitation_id>/revoke/": [("post", "invitation.manage")],
    "api/v1/invitations/<uuid:invitation_id>/resend/": [("post", "invitation.manage")],
    "api/v1/memberships/<uuid:membership_id>/": [("patch", "membership.manage")],
    "api/v1/memberships/<uuid:membership_id>/remove/": [("post", "membership.manage")],
    "api/v1/memberships/<uuid:membership_id>/transfer-ownership/": [("post", "membership.manage")],
    # Access requests (P12.3): any member asks; who decides is checked per request (D-058).
    "api/v1/access-requests/": [("post", "member")],
    "api/v1/access-requests/<uuid:request_id>/approve/": [("post", "member")],
    "api/v1/access-requests/<uuid:request_id>/decline/": [("post", "member")],
    "api/v1/access-requests/<uuid:request_id>/cancel/": [("post", "member")],
    "api/v1/access-requests/<uuid:request_id>/accept/": [("post", "member")],
    "api/v1/organizer/team-access/": [("get", "membership.view")],
    "api/v1/activity/": [("get", "activity.view")],
    "api/v1/organizer/venues/": [("get", "readiness.view")],
    "api/v1/venue-readiness/": [("post", "readiness.setup")],
    "api/v1/venue-readiness/setup-options/": [("get", "readiness.setup")],
    "api/v1/venue-readiness/<uuid:readiness_id>/": [("get", "readiness.view")],
    "api/v1/venue-readiness/<uuid:readiness_id>/update-requests/": [("post", "readiness.request_update")],
    "api/v1/readiness-checks/<uuid:check_id>/review/": [("post", "readiness.review")],
    "api/v1/readiness-checks/<uuid:check_id>/evidence/": [("post", "readiness.submit")],
    "api/v1/venue/readiness/": [("get", "readiness.venue_view")],
    "api/v1/venue/readiness/<uuid:readiness_id>/": [("get", "readiness.venue_view")],
    "api/v1/competitions/": [("get", "competition.view"), ("post", "competition.create")],
    "api/v1/competitions/<uuid:competition_id>/": [("get", "competition.view")],
    "api/v1/competitions/<uuid:competition_id>/events/": [("get", "competition.view"), ("post", "event.create")],
    # Status moves (P5.3).
    "api/v1/competitions/<uuid:competition_id>/activate/": [("post", "competition.manage_status")],
    "api/v1/competitions/<uuid:competition_id>/complete/": [("post", "competition.manage_status")],
    "api/v1/competitions/<uuid:competition_id>/cancel-preview/": [("get", "competition.manage_status")],
    "api/v1/competitions/<uuid:competition_id>/cancel/": [("post", "competition.manage_status")],
    "api/v1/competitions/<uuid:competition_id>/archive/": [("post", "competition.manage_status")],
    "api/v1/events/": [("get", "competition.view")],
    "api/v1/events/venue-options/": [("get", "event.create")],
    "api/v1/events/<uuid:event_id>/schedule/": [("post", "event.manage_status")],
    "api/v1/events/<uuid:event_id>/cancel/": [("post", "event.manage_status")],
    "api/v1/events/<uuid:event_id>/start/": [("post", "event.run")],
    "api/v1/events/<uuid:event_id>/complete/": [("post", "event.run")],
    "api/v1/events/<uuid:event_id>/abandon/": [("post", "event.run")],
    "api/v1/events/<uuid:event_id>/correct-times/": [("post", "event.run")],
    # The organizer's records of venues and teams not on the platform yet (P5.2).
    "api/v1/venue-records/": [("get", "competition.view"), ("post", "event.create")],
    "api/v1/team-records/": [("get", "competition.view"), ("post", "competition.create")],
    # Reference data (P5.1): no organization owns it; any signed-in workspace may read it.
    "api/v1/reference/sports/": [("get", "context")],
    "api/v1/reference/countries/": [("get", "context")],
    "api/v1/reference/countries/<str:code>/": [("get", "context")],
    "api/v1/reference/time-zones/": [("get", "context")],
    "api/v1/health/live/": [("get", "public")],
    "api/v1/health/ready/": [("get", "public")],
    "api/v1/schema/": [("get", "public")],
}

# Routes that exist only in some configurations (the OpenAPI schema is served with DEBUG on).
CONDITIONAL = {"api/v1/schema/"}
SAMPLE_PATHS = {
    "<str:provider>": "google",
    "<str:code>": "US",
    "<uuid:readiness_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:competition_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:event_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:check_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:invitation_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:membership_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:notification_id>": "00000000-0000-4000-8000-000000000000",
    "<uuid:request_id>": "00000000-0000-4000-8000-000000000000",
}
# Golden actors whose roles grant each permission (Doc 08 roles: access migrations 0004 and 0006,
# D-058, D-062; the lifecycle permissions of competitions migration 0009).
CLUBS = {"club_a", "club_b", "club_c"}
HOLDERS = {
    "activity.view": {
        "director",
        "coordinator",
        "officials",
        "access_manager",
        "owner",
        "viewer",
        "venue_lead",
        "venue_staff",
        *CLUBS,
    },
    "membership.view": {"director", "coordinator", "access_manager", "owner", "viewer", "venue_lead", *CLUBS},
    "membership.manage": {"access_manager", "owner"},
    "invitation.manage": {"access_manager", "owner"},
    "readiness.view": {"director", "coordinator", "reviewer", "venue_lead"},
    "readiness.request_update": {"director", "coordinator"},
    # Reviewing is READINESS_REVIEWER's alone (D-058), not the competition manager's.
    "readiness.review": {"director", "reviewer", "venue_lead"},
    "readiness.setup": {"director", "coordinator"},
    "readiness.venue_view": {"venue_lead", "venue_staff"},
    "readiness.submit": {"venue_lead", "venue_staff"},
    "competition.view": {"director", "coordinator"},
    "competition.create": {"director", "coordinator"},
    "event.create": {"director", "coordinator"},
    "competition.manage_status": {"director", "coordinator"},
    "event.manage_status": {"director", "coordinator"},
    # Running an event on the day is EVENT_LEAD's (D-057); the coordinator is COMP_MANAGER only.
    "event.run": {"director"},
}


def concrete(route: str) -> str:
    for placeholder, value in SAMPLE_PATHS.items():
        route = route.replace(placeholder, value)
    return "/" + route


def expected_allowed(rule: str, actor: str) -> bool:
    if rule == "public":
        return True
    if actor == "anonymous":
        return False
    if rule == "signed_in":
        return True
    if rule == "context":
        return actor != "undecided"
    if rule == "member":
        return actor not in ("undecided", "individual")
    return actor in HOLDERS[rule]


class PermissionMatrixTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()

    def test_every_api_endpoint_is_in_the_matrix(self):
        routes = {route for route, _ in iter_routes() if route.startswith("api/")}
        self.assertEqual(sorted(routes - MATRIX.keys()), [], "Add these endpoints to MATRIX with their access rule.")
        self.assertEqual(sorted(MATRIX.keys() - routes - CONDITIONAL), [], "These MATRIX entries no longer exist.")

    def test_every_actor_against_every_endpoint(self):
        routes = {route for route, _ in iter_routes()}
        for route, operations in MATRIX.items():
            if route not in routes:
                continue
            for method, rule in operations:
                for actor in ACTORS:
                    with self.subTest(route=route, method=method, actor=actor):
                        client = self.golden.client(actor)
                        response = getattr(client, method)(concrete(route), {}, format="json")
                        refused = response.status_code in (401, 403)
                        if expected_allowed(rule, actor):
                            self.assertFalse(refused, f"{actor} was refused: {response.content[:200]!r}")
                        else:
                            self.assertTrue(refused, f"{actor} was let through ({response.status_code})")
                            code = response.json()["error"]["code"]
                            if actor == "anonymous":
                                self.assertEqual(code, "not_authenticated")
                            elif rule == "context" or (rule not in ("public", "signed_in") and actor == "undecided"):
                                self.assertEqual(code, "context_required")
                            else:
                                self.assertEqual(code, "permission_denied")


class UninvitedOrganizationTests(TestCase):
    """Club C sees nothing that belongs to anyone else, on any path (golden-event negative case)."""

    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        deliver_due()  # build the activity feed from the set-up's events

    def feed(self, actor: str) -> list[str]:
        response = self.golden.client(actor).get("/api/v1/activity/")
        self.assertEqual(response.status_code, 200, response.content)
        return [entry["summary"] for entry in response.json()["results"]]

    def test_each_organization_sees_only_its_own_activity(self):
        riverside = self.feed("director")
        self.assertTrue(riverside)
        self.assertTrue(all("Riverside" in line for line in riverside), riverside)
        club_c = self.feed("club_c")
        self.assertTrue(all("Club C" in line for line in club_c), club_c)
        for line in club_c:
            self.assertNotIn("Riverside", line)
            self.assertNotIn("Club A", line)

    def test_session_lists_only_the_permissions_of_the_active_role(self):
        session = self.golden.client("officials").get("/api/v1/me/").json()
        self.assertEqual(session["permissions"], ["activity.view", "organization.view"])
        self.assertEqual(session["context"]["role_name"], "Event participant")
        self.assertEqual(session["context"]["roles"], [{"code": "event_participant", "name": "Event participant"}])
        self.assertEqual(self.golden.client("legacy").get("/api/v1/me/").json()["permissions"], [])
        self.assertEqual(self.golden.client("individual").get("/api/v1/me/").json()["permissions"], [])

    def test_a_member_with_several_roles_gets_their_union(self):
        session = self.golden.client("venue_lead").get("/api/v1/me/").json()
        self.assertEqual(session["context"]["role"], "venue_lead")
        self.assertEqual([r["code"] for r in session["context"]["roles"]], ["venue_lead", "readiness_reviewer"])
        self.assertEqual(
            session["permissions"],
            [
                "activity.view",
                "audit.view",
                "membership.view",
                "organization.view",
                "readiness.review",
                "readiness.submit",
                "readiness.venue_view",
                "readiness.view",
            ],
        )
