"""Seed fictional golden-event organizations and sign-in accounts.

All names are synthetic: the golden event (backend/docs/golden-event.md) with
Riverside Invitational, Northfield Arena, Clubs A and B, and Club C, which is never
invited to anything (the permission tests' negative case).
The shared password comes from ZS_DEMO_PASSWORD and is never printed. Runs only
with DEBUG on, or when ZS_ALLOW_DEMO_SEED=true is set explicitly (e.g. the local
Docker demo stack).
"""

import os

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.management import demo_readiness
from accounts.models import User
from organizations.services import ensure_organization, grant_membership

ORGANIZATIONS = {
    "organizer": ("Riverside Invitational", "organizer"),
    "venue": ("Northfield Arena", "venue"),
    "club": ("Club A", "club"),
    "club_b": ("Club B", "club"),
    "club_c": ("Club C", "club"),
}

# Doc 08 roles (D-058), as D-062 maps the earlier seed roles. The first role is the primary one.
ORGANIZER_LEAD = ("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer")
VENUE_LEAD = ("venue_lead", "readiness_reviewer")
CLUB_LEAD = ("team_coordinator",)

# email -> (full name, [(organization key, roles)])
USERS: dict[str, tuple[str, list[tuple[str, tuple[str, ...]]]]] = {
    "demo@zoikosports.test": (
        "Demo Operator",
        [("organizer", ORGANIZER_LEAD), ("venue", VENUE_LEAD), ("club", CLUB_LEAD)],
    ),
    "organizer@zoikosports.test": ("Olivia Organizer", [("organizer", ORGANIZER_LEAD)]),
    # Owns the organizer and manages who has access (Team & Access: invitations, roles, removals).
    "access@zoikosports.test": ("Avery Access", [("organizer", ("access_admin", "org_owner"))]),
    # A second owner, so a privileged grant one owner gives can be approved by the other (D-058).
    "owner@zoikosports.test": ("Oscar Owner", [("organizer", ("org_owner",))]),
    "venue@zoikosports.test": ("Victor Venue", [("venue", VENUE_LEAD)]),
    "club@zoikosports.test": ("Casey Club", [("club", CLUB_LEAD)]),
    "clubb@zoikosports.test": ("Bea Club B", [("club_b", CLUB_LEAD)]),
    "clubc@zoikosports.test": ("Cam Club C", [("club_c", CLUB_LEAD)]),
    "individual@zoikosports.test": ("Indra Individual", []),
}


class Command(BaseCommand):
    help = "Create fictional demo organizations and accounts (password from ZS_DEMO_PASSWORD)."

    def handle(self, *args, **options):
        if not (settings.DEBUG or os.environ.get("ZS_ALLOW_DEMO_SEED", "").lower() == "true"):
            raise CommandError("seed_demo runs only with DJANGO_DEBUG on or ZS_ALLOW_DEMO_SEED=true.")

        password = os.environ.get("ZS_DEMO_PASSWORD", "")
        if not password:
            raise CommandError("Set ZS_DEMO_PASSWORD to the password the demo accounts should use.")
        try:
            password_validation.validate_password(password)
        except ValidationError as exc:
            raise CommandError("ZS_DEMO_PASSWORD is too weak: " + " ".join(exc.messages)) from exc

        orgs = {}
        for key, (name, kind) in ORGANIZATIONS.items():
            # Created verified: demo organizations are usable straight away.
            orgs[key] = ensure_organization(name=name, kind=kind, jurisdiction="US-CA")

        for email, (full_name, memberships) in USERS.items():
            user = User.objects.filter(email=email).first() or User(email=email)
            user.full_name = full_name
            user.is_active = True
            user.set_password(password)
            user.save()
            for org_key, roles in memberships:
                grant_membership(user=user, organization=orgs[org_key], role=roles)
            self.stdout.write(f"  {email}")

        # The golden event's competition and venue readiness (P12.1; D-047).
        venues = demo_readiness.seed(orgs["organizer"], {orgs["venue"].name: orgs["venue"]})
        if venues:
            self.stdout.write(f"  Venue readiness set up: {', '.join(venues)}")

        self.stdout.write(self.style.SUCCESS("Demo accounts ready (password from ZS_DEMO_PASSWORD)."))
