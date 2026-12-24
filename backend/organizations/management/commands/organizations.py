"""Zoiko operator commands for organizations, until the Internal Administration product exists.

    manage.py organizations list
    manage.py organizations create --name "Riverside Invitational" --kind organizer [--jurisdiction US-CA] [--verified]
    manage.py organizations verify <organization-id>
    manage.py organizations suspend <organization-id>
    manage.py organizations reinstate <organization-id>
    manage.py organizations invite <organization-id> --email person@example.com --role venue_lead [--expires-hours 72]
    manage.py organizations revoke-invitation <invitation-id>
    manage.py organizations remove-member <organization-id> --email person@example.com [--suspend]
    manage.py organizations grant-owner <organization-id> --email person@example.com
    manage.py organizations list-requests <organization-id>
    manage.py organizations approve-request <request-id> [--note "Checked with Security"]
    manage.py organizations decline-request <request-id> [--note "…"]

Access requests that wait for a second owner and have none (`awaits Security`) are decided here
for Security until the staff console exists (D-062); each decision is audited with no actor.

IDs are the public UUIDs printed by `list` and `create`. Invitation tokens are
emailed, never printed; every change is logged with the operator-visible IDs.
"""

from argparse import ArgumentParser
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from platform_core.errors import ApiError

from ... import services
from ...models import OPEN_REQUEST_STATUSES, AccessRequest, Invitation, Membership, Organization


def _uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise CommandError(f"{value!r} is not an ID (expected a UUID; see `organizations list`).") from None


class Command(BaseCommand):
    help = "Create, verify, suspend and reinstate organizations; invite members and remove access."

    def add_arguments(self, parser: ArgumentParser) -> None:
        commands = parser.add_subparsers(dest="action", required=True)

        commands.add_parser("list", help="List organizations with their IDs and status.")

        create = commands.add_parser("create", help="Create an organization (pending verification by default).")
        create.add_argument("--name", required=True)
        create.add_argument("--kind", required=True, choices=Organization.Kind.values)
        create.add_argument("--jurisdiction", default="")
        create.add_argument("--verified", action="store_true", help="Create it already verified.")

        for name, text in (
            ("verify", "Verify a pending organization so its members get its workspace."),
            ("suspend", "Suspend an organization: members lose its workspace on their next request."),
            ("reinstate", "Lift a suspension."),
        ):
            command = commands.add_parser(name, help=text)
            command.add_argument("organization")

        invite = commands.add_parser("invite", help="Email a single-use invitation to join an organization.")
        invite.add_argument("organization")
        invite.add_argument("--email", required=True)
        invite.add_argument("--role", required=True)
        invite.add_argument("--expires-hours", type=int, default=None, help="Default: INVITATION_TTL_HOURS (72).")

        revoke = commands.add_parser("revoke-invitation", help="Revoke a pending invitation.")
        revoke.add_argument("invitation")

        remove = commands.add_parser("remove-member", help="Revoke (or suspend) a member's access.")
        remove.add_argument("organization")
        remove.add_argument("--email", required=True)
        remove.add_argument("--suspend", action="store_true", help="Suspend instead of revoking.")

        owner = commands.add_parser(
            "grant-owner", help="Make an active member the organization's owner too (org_owner, D-058)."
        )
        owner.add_argument("organization")
        owner.add_argument("--email", required=True)

        listing = commands.add_parser("list-requests", help="List an organization's open access requests.")
        listing.add_argument("organization")
        for name, text in (
            ("approve-request", "Approve an access request for Security (D-062) and apply it."),
            ("decline-request", "Decline an access request for Security (D-062)."),
        ):
            command = commands.add_parser(name, help=text)
            command.add_argument("request")
            command.add_argument("--note", default="")

    def handle(self, *args: Any, **options: Any) -> None:
        action = options["action"].replace("-", "_")
        try:
            getattr(self, f"do_{action}")(options)
        except ApiError as exc:
            details = "; ".join(f"{field}: {' '.join(msgs)}" for field, msgs in (exc.fields or {}).items())
            raise CommandError(f"{exc.message} {details}".strip()) from None

    def _organization(self, value: str) -> Organization:
        organization = Organization.objects.filter(public_id=_uuid(value)).first()
        if organization is None:
            raise CommandError(f"No organization with ID {value}.")
        return organization

    def _report(self, organization: Organization) -> None:
        self.stdout.write(
            f"{organization.public_id}  {organization.kind:<9}  {organization.status:<9}  {organization.name}"
        )

    def do_list(self, options: dict[str, Any]) -> None:
        for organization in Organization.objects.order_by("name", "pk"):
            self._report(organization)

    def do_create(self, options: dict[str, Any]) -> None:
        organization = services.create_organization(
            name=options["name"],
            kind=options["kind"],
            jurisdiction=options["jurisdiction"],
            verified=options["verified"],
        )
        self._report(organization)

    def do_verify(self, options: dict[str, Any]) -> None:
        self._report(services.verify_organization(self._organization(options["organization"])))

    def do_suspend(self, options: dict[str, Any]) -> None:
        self._report(services.suspend_organization(self._organization(options["organization"])))

    def do_reinstate(self, options: dict[str, Any]) -> None:
        self._report(services.reinstate_organization(self._organization(options["organization"])))

    def do_invite(self, options: dict[str, Any]) -> None:
        hours = options["expires_hours"]
        if hours is not None and not 1 <= hours <= 720:
            raise CommandError("--expires-hours must be between 1 and 720.")
        invitation, _token = services.create_invitation(
            organization=self._organization(options["organization"]),
            email=options["email"],
            role=options["role"],
            ttl=timedelta(hours=hours) if hours else None,
        )
        self.stdout.write(
            f"Invitation {invitation.public_id} emailed; it expires {invitation.expires_at:%Y-%m-%d %H:%M} UTC."
        )

    def do_revoke_invitation(self, options: dict[str, Any]) -> None:
        invitation = Invitation.objects.filter(public_id=_uuid(options["invitation"])).first()
        if invitation is None:
            raise CommandError(f"No invitation with ID {options['invitation']}.")
        invitation = services.revoke_invitation(invitation)
        self.stdout.write(f"Invitation {invitation.public_id} is {invitation.status}.")

    def do_remove_member(self, options: dict[str, Any]) -> None:
        organization = self._organization(options["organization"])
        user = get_user_model().objects.filter(email__iexact=options["email"].strip()).first()
        status_value = Membership.Status.SUSPENDED if options["suspend"] else Membership.Status.REVOKED
        membership = (
            services.set_membership_status(user=user, organization=organization, status_value=status_value)
            if user is not None
            else None
        )
        if membership is None:
            raise CommandError("That account is not a member of this organization.")
        self.stdout.write(f"Membership {membership.public_id} is {membership.status}.")

    def do_grant_owner(self, options: dict[str, Any]) -> None:
        organization = self._organization(options["organization"])
        user = get_user_model().objects.filter(email__iexact=options["email"].strip()).first()
        if user is None:
            raise CommandError("That account is not a member of this organization.")
        membership = services.add_member_role(user=user, organization=organization, role="org_owner")
        roles = ", ".join(services.roles_of(membership))
        self.stdout.write(f"Membership {membership.public_id} holds: {roles}.")

    def do_list_requests(self, options: dict[str, Any]) -> None:
        organization = self._organization(options["organization"])
        rows = AccessRequest.objects.filter(organization=organization, status__in=OPEN_REQUEST_STATUSES).order_by(
            "created_at", "pk"
        )
        for row in rows:
            state = services.request_state(row)
            security = "  awaits Security" if state != "expired" and services.awaits_security(row) else ""
            who = row.membership.user.email if row.membership is not None else row.email
            roles = ",".join(services.request_roles(row)) or "-"
            self.stdout.write(f"{row.public_id}  {row.kind:<18}  {state:<16}  {who}  {roles}{security}")

    def _request(self, value: str) -> AccessRequest:
        access_request = AccessRequest.objects.select_related("organization").filter(public_id=_uuid(value)).first()
        if access_request is None:
            raise CommandError(f"No access request with ID {value}.")
        return access_request

    def do_approve_request(self, options: dict[str, Any]) -> None:
        access_request = self._request(options["request"])
        access_request = services.approve_request(
            organization=access_request.organization,
            request_id=access_request.public_id,
            actor=None,
            note=options["note"],
            operator=True,
        )
        self.stdout.write(f"Access request {access_request.public_id} is {access_request.status}.")

    def do_decline_request(self, options: dict[str, Any]) -> None:
        access_request = self._request(options["request"])
        access_request = services.decline_request(
            organization=access_request.organization,
            request_id=access_request.public_id,
            actor=None,
            note=options["note"],
            operator=True,
        )
        self.stdout.write(f"Access request {access_request.public_id} is {access_request.status}.")
