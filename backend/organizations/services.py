"""Write operations of the organizations module (the public write interface).

- Organizations start PENDING and grant no workspace until verified (FSD D11:
  no default entitlement). Verification, suspension and reinstatement are
  Zoiko operations (`manage.py organizations ...`) until the Internal
  Administration product exists.
- Joining an organization happens only by accepting an invitation: single-use,
  expiring, sent to one email address and accepted only by the account with
  that address. A role picked at sign-up or a sign-in tile is never a grant.
- Roles come from the access catalogue, and only roles offered for the
  organization's kind can be given (P3).
- Each operation runs in one transaction that also writes its audit entry (P3)
  and its event (P4), so a change, its audit record and its event commit or roll
  back together. Refusals are audited too, outside the refused transaction.
- Concurrent accepts of the same invitation are serialised by a row lock, so
  exactly one succeeds.
"""

import logging
import re
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status

from access.selectors import assignable_role, assignable_roles, role_names
from audit.services import record
from outbox.services import publish
from platform_core.concurrency import RecordGone, VersionConflict
from platform_core.errors import ApiError

from . import emails, events, policies
from .models import (
    OPEN_REQUEST_STATUSES,
    AccessRequest,
    AccessRequestRole,
    Invitation,
    InvitationRole,
    Membership,
    MembershipRole,
    Organization,
)
from .policies import OWNER, Grantor
from .tokens import hash_token, new_token

logger = logging.getLogger(__name__)

ROLE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,59}$")
_CREATE_ATTEMPTS = 3

INVALID_INVITATION = "This invitation link isn't valid. Ask the organization to send you a new one."


def _validation_error(field: str, message: str) -> ApiError:
    return ApiError("validation_error", message, fields={field: [message]})


def normalize_role(role: str) -> str:
    value = (role or "").strip().lower()
    if not ROLE_PATTERN.match(value):
        raise _validation_error(
            "role",
            "Use 2-60 lowercase letters, digits or underscores, starting with a letter (for example venue_manager).",
        )
    return value


def role_for(organization: Organization, role: str) -> str:
    """The role code if the catalogue offers it for this organization's kind; else a validation error."""
    code = normalize_role(role)
    if assignable_role(code, organization.kind) is None:
        offered = ", ".join(r.code for r in assignable_roles(organization.kind)) or "none"
        raise _validation_error("role", f"Choose a role offered for a {organization.kind} organization: {offered}.")
    return code


def normalize_email(email: str) -> str:
    value = (email or "").strip().lower()
    if "@" not in value or value.startswith("@") or value.endswith("@") or len(value) > 254:
        raise _validation_error("email", "Enter a valid email address.")
    return value


def _actor_public_id(actor: Any) -> str | None:
    return str(actor.public_id) if getattr(actor, "is_authenticated", False) else None


# --- Organizations ------------------------------------------------------------


def create_organization(
    *, name: str, kind: str, jurisdiction: str = "", verified: bool = False, actor: Any = None
) -> Organization:
    name = (name or "").strip()
    if not name or len(name) > 200:
        raise _validation_error("name", "Enter a name of up to 200 characters.")
    if kind not in Organization.Kind.values:
        raise _validation_error("kind", f"Choose one of: {', '.join(Organization.Kind.values)}.")
    jurisdiction = (jurisdiction or "").strip().upper()
    if len(jurisdiction) > 8:
        raise _validation_error("jurisdiction", "Use an ISO 3166 code such as US-CA.")
    now = timezone.now()
    with transaction.atomic():
        organization = Organization.objects.create(
            name=name,
            kind=kind,
            jurisdiction=jurisdiction,
            status=Organization.Status.ACTIVE if verified else Organization.Status.PENDING,
            verified_at=now if verified else None,
        )
        record(
            "organization.created",
            actor=actor,
            target=("organization", organization.public_id),
            details={"kind": kind, "status": organization.status},
        )
    logger.info("Organization created organization=%s status=%s", organization.public_id, organization.status)
    return organization


def ensure_organization(*, name: str, kind: str, jurisdiction: str = "") -> Organization:
    """The verified organization with this name and kind, created if missing (demo data and fixtures)."""
    existing = Organization.objects.filter(name=name, kind=kind).order_by("pk").first()
    if existing is None:
        return create_organization(name=name, kind=kind, jurisdiction=jurisdiction, verified=True)
    if existing.status == Organization.Status.PENDING:
        return verify_organization(existing)
    return existing


def _change_organization_status(organization: Organization, new_status: str, action: str, actor: Any) -> None:
    """Inside the caller's transaction: save, audit and publish an organization status change."""
    previous = organization.status
    organization.status = new_status
    fields = ["status", "updated_at"]
    if new_status == Organization.Status.ACTIVE and organization.verified_at is None:
        organization.verified_at = timezone.now()
        fields.append("verified_at")
    organization.save(update_fields=fields)
    record(
        action,
        actor=actor,
        target=("organization", organization.public_id),
        details={"status": new_status, "previous_status": previous},
    )
    publish(
        events.ORGANIZATION_STATUS_CHANGED,
        {"organization_id": str(organization.public_id), "status": new_status, "previous_status": previous},
        aggregate=("organization", organization.public_id),
        organization_id=organization.public_id,
    )
    logger.info("Organization %s organization=%s status=%s", action.split(".")[1], organization.public_id, new_status)


def verify_organization(organization: Organization, *, actor: Any = None) -> Organization:
    """PENDING -> ACTIVE. Verifying an active organization changes nothing."""
    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(pk=organization.pk)
        if organization.status == Organization.Status.SUSPENDED:
            raise ApiError(
                "organization_suspended",
                "This organization is suspended; reinstate it instead.",
                status.HTTP_409_CONFLICT,
            )
        if organization.status == Organization.Status.PENDING:
            _change_organization_status(organization, Organization.Status.ACTIVE, "organization.verified", actor)
    return organization


def suspend_organization(organization: Organization, *, actor: Any = None) -> Organization:
    """Every member loses this workspace on their next request."""
    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(pk=organization.pk)
        if organization.status != Organization.Status.SUSPENDED:
            _change_organization_status(organization, Organization.Status.SUSPENDED, "organization.suspended", actor)
    return organization


def reinstate_organization(organization: Organization, *, actor: Any = None) -> Organization:
    """SUSPENDED -> ACTIVE, or back to PENDING if it was never verified."""
    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(pk=organization.pk)
        if organization.status == Organization.Status.SUSPENDED:
            target = Organization.Status.ACTIVE if organization.verified_at else Organization.Status.PENDING
            _change_organization_status(organization, target, "organization.reinstated", actor)
    return organization


# --- Memberships --------------------------------------------------------------


def roles_for(organization: Organization, roles: str | Sequence[str]) -> list[str]:
    """The role codes, primary first and without repeats, if the catalogue offers each for this
    organization's kind; else a validation error. A member may hold several roles (D-058)."""
    requested = [roles] if isinstance(roles, str) else list(roles)
    codes = list(dict.fromkeys(role_for(organization, role) for role in requested))
    if not codes:
        raise _validation_error("roles", "Choose at least one role.")
    return codes


def roles_of(membership: Membership) -> list[str]:
    """Every role the member holds, primary first."""
    others = membership.roles.exclude(role_id=membership.role_id).order_by("pk").values_list("role_id", flat=True)
    return [str(membership.role_id), *(str(code) for code in others)]


def _set_roles(membership: Membership, codes: list[str]) -> None:
    """Inside the caller's transaction: the member holds exactly `codes`, the first one primary.

    Saves the primary role; the caller saves the membership's other changed fields.
    """
    membership.role_id = codes[0]  # the role's code (to_field="code")
    if membership._state.adding:
        membership.save()
    else:
        membership.save(update_fields=["role", "updated_at"])
    membership.roles.exclude(role_id__in=codes).delete()
    held = {str(code) for code in membership.roles.values_list("role_id", flat=True)}
    MembershipRole.objects.bulk_create(
        MembershipRole(membership=membership, role_id=code) for code in codes if code not in held
    )


def grant_membership(
    *, user: Any, organization: Organization, role: str | Sequence[str], actor: Any = None
) -> Membership:
    """Make `user` an active member holding exactly `role` (a code, or several codes with the
    primary first) (operators, demo data and fixtures)."""
    codes = roles_for(organization, role)
    with transaction.atomic():
        membership = Membership.objects.select_for_update().filter(user=user, organization=organization).first()
        if (
            membership is not None
            and roles_of(membership) == codes
            and membership.status == Membership.Status.ACTIVE
            and membership.valid_from is None
            and membership.valid_to is None
        ):
            return membership
        if membership is None:
            membership = Membership(user=user, organization=organization)
            _set_roles(membership, codes)
        else:
            _set_roles(membership, codes)
            membership.status = Membership.Status.ACTIVE
            membership.valid_from = membership.valid_to = None
            membership.version += 1
            membership.save(update_fields=["status", "valid_from", "valid_to", "version", "updated_at"])
        record(
            "membership.granted",
            actor=actor,
            target=("membership", membership.public_id),
            details={"organization": str(organization.public_id), "role": codes[0], "roles": codes},
        )
        publish(
            events.MEMBERSHIP_GRANTED,
            {
                "membership_id": str(membership.public_id),
                "organization_id": str(organization.public_id),
                "user_id": str(user.public_id),
                "role": codes[0],
                "roles": codes,
            },
            aggregate=("membership", membership.public_id),
            organization_id=organization.public_id,
        )
    return membership


def add_member_role(*, user: Any, organization: Organization, role: str, actor: Any = None) -> Membership:
    """Give an active member one more role, keeping the others (operators, e.g. naming an owner)."""
    code = role_for(organization, role)
    with transaction.atomic():
        membership = (
            Membership.objects.select_for_update()
            .filter(user=user, organization=organization, status=Membership.Status.ACTIVE)
            .first()
        )
        if membership is None:
            raise _validation_error("email", f"That account is not an active member of {organization.name}.")
        previous = roles_of(membership)
        if code in previous:
            return membership
        _set_roles(membership, [*previous, code])
        membership.version += 1
        membership.save(update_fields=["version", "updated_at"])
        _record_roles_changed(membership, organization, previous, [*previous, code], actor)
    logger.info("Membership role added membership=%s role=%s", membership.public_id, code)
    return membership


def _record_roles_changed(
    membership: Membership, organization: Organization, previous: list[str], codes: list[str], actor: Any
) -> None:
    record(
        "membership.role_changed",
        actor=actor,
        target=("membership", membership.public_id),
        details={"role": codes[0], "previous_role": previous[0], "roles": codes, "previous_roles": previous},
    )
    publish(
        events.MEMBERSHIP_ROLE_CHANGED,
        {
            "membership_id": str(membership.public_id),
            "organization_id": str(organization.public_id),
            "user_id": str(membership.user.public_id),
            "role": codes[0],
            "previous_role": previous[0],
            "roles": codes,
            "previous_roles": previous,
        },
        aggregate=("membership", membership.public_id),
        organization_id=organization.public_id,
    )


def set_membership_status(
    *, user: Any, organization: Organization, status_value: str, actor: Any = None
) -> Membership | None:
    """Suspend, revoke or reactivate a membership; the member's very next request reflects it."""
    if status_value not in {Membership.Status.ACTIVE, Membership.Status.SUSPENDED, Membership.Status.REVOKED}:
        raise _validation_error("status", "Choose active, suspended or revoked.")
    with transaction.atomic():
        membership = Membership.objects.select_for_update().filter(user=user, organization=organization).first()
        if membership is None:
            return None
        previous = membership.status
        if previous != status_value:
            membership.status = status_value
            membership.version += 1
            membership.save(update_fields=["status", "version", "updated_at"])
            record(
                "membership.status_changed",
                actor=actor,
                target=("membership", membership.public_id),
                details={"status": status_value, "previous_status": previous},
            )
            publish(
                events.MEMBERSHIP_STATUS_CHANGED,
                {
                    "membership_id": str(membership.public_id),
                    "organization_id": str(organization.public_id),
                    "user_id": str(user.public_id),
                    "status": status_value,
                    "previous_status": previous,
                },
                aggregate=("membership", membership.public_id),
                organization_id=organization.public_id,
            )
            logger.info(
                "Membership status changed membership=%s organization=%s status=%s",
                membership.public_id,
                organization.public_id,
                status_value,
            )
    return membership


# --- Invitations --------------------------------------------------------------


def _publish_revoked(invitation: Invitation) -> None:
    publish(
        events.INVITATION_REVOKED,
        {"invitation_id": str(invitation.public_id), "organization_id": str(invitation.organization.public_id)},
        aggregate=("invitation", invitation.public_id),
        organization_id=invitation.organization.public_id,
    )


def create_invitation(
    *,
    organization: Organization,
    email: str,
    role: str | Sequence[str],
    invited_by: Any = None,
    ttl: timedelta | None = None,
    name: str = "",
    message: str = "",
) -> tuple[Invitation, str]:
    """Invite `email` to `organization` with `role` (a code, or several codes with the primary
    first, D-058); returns the invitation and its one-time token.

    The token is emailed once (after commit) and never stored. An earlier
    pending invitation for the same address is revoked, so only the newest link works.
    `name` is how the inviter named the person; `message` goes into the email only.
    """
    email = normalize_email(email)
    if organization.status != Organization.Status.ACTIVE:
        raise ApiError(
            "organization_unavailable",
            "Only verified, active organizations can invite members.",
            status.HTTP_409_CONFLICT,
        )
    codes = roles_for(organization, role)
    code = codes[0]
    expires_at = timezone.now() + (ttl or settings.INVITATION_TTL)
    token = new_token()

    for attempt in range(1, _CREATE_ATTEMPTS + 1):
        try:
            with transaction.atomic():
                # Serialises invitations per organization: concurrent invites for one
                # address apply one after another, and the last one wins.
                Organization.objects.select_for_update().filter(pk=organization.pk).first()
                replaced = list(
                    Invitation.objects.select_related("organization").filter(
                        organization=organization, email=email, status=Invitation.Status.PENDING
                    )
                )
                now = timezone.now()
                for old in replaced:
                    old.status, old.revoked_at = Invitation.Status.REVOKED, now
                    old.save(update_fields=["status", "revoked_at", "updated_at"])
                    record(
                        "invitation.revoked",
                        actor=invited_by,
                        target=("invitation", old.public_id),
                        details={"reason": "replaced"},
                    )
                    _publish_revoked(old)
                invitation = Invitation.objects.create(
                    organization=organization,
                    email=email,
                    role_id=code,
                    token_hash=hash_token(token),
                    expires_at=expires_at,
                    invited_by=invited_by,
                    name=name.strip(),
                )
                InvitationRole.objects.bulk_create(InvitationRole(invitation=invitation, role_id=c) for c in codes)
                record(
                    "invitation.created",
                    actor=invited_by,
                    target=("invitation", invitation.public_id),
                    details={"organization": str(organization.public_id), "role": code, "roles": codes},
                )
                payload: dict[str, Any] = {
                    "invitation_id": str(invitation.public_id),
                    "organization_id": str(organization.public_id),
                    "role": code,
                    "roles": codes,
                }
                if (inviter := _actor_public_id(invited_by)) is not None:
                    payload["invited_by"] = inviter
                publish(
                    events.INVITATION_CREATED,
                    payload,
                    aggregate=("invitation", invitation.public_id),
                    organization_id=organization.public_id,
                )
            break
        except IntegrityError:
            # A concurrent invitation for the same address committed first: replace it.
            if attempt == _CREATE_ATTEMPTS:
                raise ApiError(
                    "invitation_conflict",
                    "Another invitation for this address is being created. Try again.",
                    status.HTTP_409_CONFLICT,
                ) from None

    transaction.on_commit(lambda: emails.send_invitation(invitation, token, message=message, inviter=invited_by))
    logger.info(
        "Invitation created invitation=%s organization=%s expires_at=%s",
        invitation.public_id,
        organization.public_id,
        invitation.expires_at.isoformat(),
    )
    return invitation, token


def revoke_invitation(invitation: Invitation, *, actor: Any = None) -> Invitation:
    with transaction.atomic():
        invitation = Invitation.objects.select_for_update().select_related("organization").get(pk=invitation.pk)
        if invitation.status == Invitation.Status.PENDING:
            invitation.status = Invitation.Status.REVOKED
            invitation.revoked_at = timezone.now()
            invitation.save(update_fields=["status", "revoked_at", "updated_at"])
            record("invitation.revoked", actor=actor, target=("invitation", invitation.public_id))
            _publish_revoked(invitation)
            logger.info("Invitation revoked invitation=%s", invitation.public_id)
    return invitation


def invitation_state(invitation: Invitation) -> str:
    """pending, expired, accepted or revoked (expiry is evaluated now, not stored)."""
    if invitation.status == Invitation.Status.PENDING and invitation.expires_at <= timezone.now():
        return "expired"
    return str(invitation.status)


def invitation_roles(invitation: Invitation) -> list[str]:
    """Every role the invitation gives, primary first."""
    others = invitation.roles.exclude(role_id=invitation.role_id).order_by("pk").values_list("role_id", flat=True)
    return [str(invitation.role_id), *(str(code) for code in others)]


def _inviter_still_may(invitation: Invitation, codes: list[str]) -> bool:
    """Re-checked on acceptance (D-058): a member who invited must still be allowed to give these
    roles. Invitations from Zoiko operators and demo set-up (no membership) are not re-checked."""
    if invitation.invited_by_id is None:
        return True
    inviter = Membership.objects.filter(user_id=invitation.invited_by_id, organization=invitation.organization).first()
    if inviter is None:
        return True
    grantor = grantor_of(invitation.organization, inviter.user)
    return set(codes) <= set(policies.grantable(grantor, codes))


def accept_invitation(*, token: str, user: Any) -> Membership:
    """Join the invitation's organization; exactly one of any concurrent accepts succeeds.

    A refused attempt is audited (outcome "denied", with the refusal code).
    """
    seen: dict[str, Any] = {}
    try:
        return _accept(token, user, seen)
    except ApiError as exc:
        target = ("invitation", seen["invitation"]) if "invitation" in seen else None
        record("invitation.accept_refused", outcome="denied", actor=user, target=target, details={"code": exc.code})
        raise


def _accept(token: str, user: Any, seen: dict[str, Any]) -> Membership:
    with transaction.atomic():
        invitation = (
            Invitation.objects.select_for_update(of=("self",))
            .select_related("organization")
            .filter(token_hash=hash_token(token or ""))
            .first()
        )
        if invitation is not None:
            seen["invitation"] = invitation.public_id
        if invitation is None or invitation.status == Invitation.Status.REVOKED:
            raise ApiError("invitation_invalid", INVALID_INVITATION)
        if invitation.status == Invitation.Status.ACCEPTED:
            raise ApiError("invitation_used", "This invitation has already been used.", status.HTTP_409_CONFLICT)
        if invitation_state(invitation) == "expired":
            raise ApiError(
                "invitation_expired", "This invitation has expired. Ask the organization to send you a new one."
            )
        organization = invitation.organization
        if organization.status != Organization.Status.ACTIVE:
            raise ApiError("invitation_invalid", INVALID_INVITATION)
        codes = invitation_roles(invitation)
        if not _inviter_still_may(invitation, codes):
            raise ApiError("invitation_invalid", INVALID_INVITATION)
        if user.email.lower() != invitation.email:
            raise ApiError(
                "invitation_email_mismatch",
                "This invitation was sent to a different email address. Sign in with that address to accept it.",
                status.HTTP_403_FORBIDDEN,
            )

        membership = Membership.objects.select_for_update().filter(user=user, organization=organization).first()
        now = timezone.now()
        if (
            membership is not None
            and membership.status == Membership.Status.ACTIVE
            and (membership.valid_to is None or membership.valid_to > now)
        ):
            raise ApiError(
                "already_member", f"You're already a member of {organization.name}.", status.HTTP_409_CONFLICT
            )
        if membership is None:
            membership = Membership(user=user, organization=organization)
            _set_roles(membership, codes)
        else:
            # A removed or suspended member re-invited by the organization comes back with the new roles only.
            _set_roles(membership, codes)
            membership.status = Membership.Status.ACTIVE
            membership.valid_from = None
            membership.valid_to = None
            membership.version += 1
            membership.save(update_fields=["status", "valid_from", "valid_to", "version", "updated_at"])

        invitation.status = Invitation.Status.ACCEPTED
        invitation.accepted_by = user
        invitation.accepted_at = now
        invitation.save(update_fields=["status", "accepted_by", "accepted_at", "updated_at"])
        record(
            "invitation.accepted",
            actor=user,
            target=("invitation", invitation.public_id),
            details={"organization": str(organization.public_id), "role": codes[0], "roles": codes},
        )
        publish(
            events.INVITATION_ACCEPTED,
            {
                "invitation_id": str(invitation.public_id),
                "organization_id": str(organization.public_id),
                "membership_id": str(membership.public_id),
                "user_id": str(user.public_id),
                "role": codes[0],
                "roles": codes,
            },
            aggregate=("invitation", invitation.public_id),
            organization_id=organization.public_id,
        )

    logger.info(
        "Invitation accepted invitation=%s organization=%s membership=%s",
        invitation.public_id,
        organization.public_id,
        membership.public_id,
    )
    return membership


# --- Team & Access: self-service by the organization's own members (P12.3, D-058, D-062) ---
#
# Who may act at all is the view's permission check (invitation.manage, membership.manage);
# organizations.policies narrows what they may give:
# - an owner gives every offered role but ownership; an access administrator only the five roles
#   D-058 lets it delegate, and changes only members who hold nothing else;
# - nobody changes their own access, approves their own request or a request about themselves;
# - there is always at least one active owner;
# - a privileged role an owner gives waits for a second owner (or Security, when there is none)
#   after the owner re-entered their password (step-up, D-062).
# Grants cover the whole organization: scoped and temporary grants are P12.17 (deferred).

# An access request waits this long for its decision, like an invitation (D-058).
REQUEST_TTL = timedelta(hours=72)

STEP_UP_MESSAGE = "Confirm your password to continue: giving a privileged role or ownership needs it (D-062)."


def _step_up_required() -> ApiError:
    return ApiError("step_up_required", STEP_UP_MESSAGE, status.HTTP_403_FORBIDDEN)


def _active(queryset: Any) -> Any:
    """Active memberships inside their validity window."""
    now = timezone.now()
    return queryset.filter(status=Membership.Status.ACTIVE).filter(
        Q(valid_from__isnull=True) | Q(valid_from__lte=now), Q(valid_to__isnull=True) | Q(valid_to__gt=now)
    )


def grantor_of(organization: Organization, user: Any) -> Grantor:
    """The roles `user` actively holds in `organization` (none for anyone else)."""
    if not getattr(user, "is_authenticated", False):
        return Grantor(frozenset())
    memberships = _active(Membership.objects.filter(organization=organization, user=user))
    codes = MembershipRole.objects.filter(membership__in=memberships).values_list("role_id", flat=True)
    return Grantor(frozenset(str(code) for code in codes))


def may_manage(grantor: Grantor, roles: Sequence[str]) -> bool:
    """May a member holding `grantor`'s roles change someone holding `roles` (D-058)?"""
    return policies.may_change(grantor, roles)


def is_privileged(role_code: str) -> bool:
    """Does giving this role wait for a second owner (D-058)?"""
    return role_code in policies.PRIVILEGED


def grantable_roles(organization: Organization, user: Any) -> list[Any]:
    """The roles (catalogue rows, in order) `user` may give in `organization` (D-058)."""
    offered = assignable_roles(organization.kind)
    allowed = set(policies.grantable(grantor_of(organization, user), [role.code for role in offered]))
    return [role for role in offered if role.code in allowed]


def _check_grantable(grantor: Grantor, organization: Organization, codes: list[str], keep: set[str]) -> None:
    """Every role in `codes` is one `grantor` may give, or one the member already holds and keeps
    (ownership)."""
    allowed = set(policies.grantable(grantor, codes)) | keep
    refused = [code for code in codes if code not in allowed]
    if refused:
        names = ", ".join(role_names(refused).get(code, code) for code in refused)
        message = (
            f"Your role can't give {names}. Ownership moves only by a transfer."
            if refused == [OWNER]
            else f"Your role can't give {names}."
        )
        raise _validation_error("roles", message)


def _active_owner_ids(organization: Organization) -> set[int]:
    memberships = _active(Membership.objects.filter(organization=organization))
    rows = MembershipRole.objects.filter(membership__in=memberships, role_id=OWNER)
    return set(rows.values_list("membership__user_id", flat=True))


def _ensure_other_owner(organization: Organization, membership: Membership) -> None:
    """There is always at least one active owner (D-058)."""
    if not _active_owner_ids(organization) - {membership.user_id}:
        raise ApiError(
            "last_owner",
            "This is the organization's only owner. Transfer ownership to another member first.",
            status.HTTP_409_CONFLICT,
        )


def _apply_roles(membership: Membership, codes: list[str], actor: Any) -> None:
    """Inside the caller's transaction: the member now holds exactly `codes` (audited, published)."""
    previous = roles_of(membership)
    if previous == codes:
        return
    if OWNER in previous and OWNER not in codes:
        _ensure_other_owner(membership.organization, membership)
    _set_roles(membership, codes)
    membership.version += 1
    membership.save(update_fields=["version", "updated_at"])
    _record_roles_changed(membership, membership.organization, previous, codes, actor)


# --- Members and invitations ---


def _team_membership(organization: Organization, membership_id: Any, actor: Any, version: int) -> Membership:
    """A member `actor` may change: locked, current, not the actor, within their delegation."""
    membership = (
        Membership.objects.select_for_update()
        .select_related("user", "organization")
        .filter(organization=organization, public_id=membership_id)
        .exclude(status=Membership.Status.REVOKED)
        .first()
    )
    if membership is None:
        raise RecordGone()
    if membership.user_id == getattr(actor, "pk", None):
        raise ApiError("own_access", "You can't change your own access.", status.HTTP_403_FORBIDDEN)
    if not policies.may_change(grantor_of(organization, actor), roles_of(membership)):
        raise ApiError(
            "protected_member",
            "Only an owner can change this member's access: they hold a role an access administrator can't give.",
            status.HTTP_403_FORBIDDEN,
        )
    if membership.version != version:
        raise VersionConflict(membership.version)
    return membership


def invite_member(
    *,
    organization: Organization,
    actor: Any,
    email: str,
    role: str | Sequence[str],
    name: str = "",
    message: str = "",
    stepped_up: bool = False,
) -> Invitation | AccessRequest:
    """Invite someone with one or more roles (needs invitation.manage, checked by the view).

    A privileged role from an owner does not send anything yet: it becomes an access request
    for a second owner, after step-up; the invitation is emailed when it is approved.
    """
    email = normalize_email(email)
    codes = roles_for(organization, role)
    grantor = grantor_of(organization, actor)
    _check_grantable(grantor, organization, codes, keep=set())
    if Membership.objects.filter(
        organization=organization, user__email__iexact=email, status=Membership.Status.ACTIVE
    ).exists():
        raise ApiError(
            "already_member", f"{email} is already a member of {organization.name}.", status.HTTP_409_CONFLICT
        )
    if policies.needs_approval(grantor, set(), codes):
        if not stepped_up:
            raise _step_up_required()
        with transaction.atomic():
            return _new_request(
                organization=organization,
                kind=AccessRequest.Kind.INVITATION,
                actor=actor,
                roles=codes,
                email=email,
                name=name.strip(),
                message=message.strip(),
            )
    invitation, _ = create_invitation(
        organization=organization, email=email, role=codes, invited_by=actor, name=name, message=message
    )
    return invitation


def _team_invitation(organization: Organization, invitation_id: Any, actor: Any) -> Invitation:
    """A pending invitation of the acting organization that `actor` may handle; anything else 404."""
    invitation = Invitation.objects.filter(
        organization=organization, public_id=invitation_id, status=Invitation.Status.PENDING
    ).first()
    if invitation is None:
        raise RecordGone()
    if not policies.may_change(grantor_of(organization, actor), invitation_roles(invitation)):
        raise ApiError(
            "protected_member",
            "Only an owner can handle this invitation: it gives a role an access administrator can't give.",
            status.HTTP_403_FORBIDDEN,
        )
    return invitation


def withdraw_invitation(*, organization: Organization, invitation_id: Any, actor: Any) -> Invitation:
    """Withdraw a pending invitation of the acting organization; anything else answers 404."""
    return revoke_invitation(_team_invitation(organization, invitation_id, actor), actor=actor)


def resend_invitation(*, organization: Organization, invitation_id: Any, actor: Any) -> Invitation:
    """Send a pending (or expired) invitation again with the same roles: the earlier link stops
    working and the new one has the full lifetime (D-058). Already approved, so no new approval."""
    old = _team_invitation(organization, invitation_id, actor)
    invitation, _ = create_invitation(
        organization=organization, email=old.email, role=invitation_roles(old), invited_by=actor, name=old.name
    )
    return invitation


def change_member_role(
    *,
    organization: Organization,
    membership_id: Any,
    role: str | Sequence[str],
    version: int,
    actor: Any,
    stepped_up: bool = False,
) -> Membership | AccessRequest:
    """Give a member exactly these roles, primary first (needs membership.manage, checked by the view).

    Adding a privileged role as an owner returns an access request for a second owner instead
    (after step-up); nothing changes until it is approved.
    """
    codes = roles_for(organization, role)
    grantor = grantor_of(organization, actor)
    with transaction.atomic():
        membership = _team_membership(organization, membership_id, actor, version)
        previous = roles_of(membership)
        if previous == codes:
            return membership
        _check_grantable(grantor, organization, codes, keep=set(previous) & {OWNER})
        if OWNER in previous and OWNER not in codes:
            _ensure_other_owner(organization, membership)
        if policies.needs_approval(grantor, previous, codes):
            if not stepped_up:
                raise _step_up_required()
            return _new_request(
                organization=organization,
                kind=AccessRequest.Kind.ROLE_CHANGE,
                actor=actor,
                roles=codes,
                membership=membership,
                base_version=membership.version,
            )
        _apply_roles(membership, codes, actor)
    logger.info("Membership role changed membership=%s roles=%s", membership.public_id, ",".join(codes))
    return membership


def remove_member(*, organization: Organization, membership_id: Any, version: int, actor: Any) -> Membership:
    """End a member's access at once (needs membership.manage, checked by the view)."""
    with transaction.atomic():
        membership = _team_membership(organization, membership_id, actor, version)
        if OWNER in roles_of(membership):
            _ensure_other_owner(organization, membership)
        removed = set_membership_status(
            user=membership.user, organization=organization, status_value=Membership.Status.REVOKED, actor=actor
        )
    if removed is None:
        raise RecordGone()
    return removed


# --- Access requests: approvals, members asking for a role, ownership transfers ---


def request_roles(access_request: AccessRequest) -> list[str]:
    """The roles a request names, primary first."""
    return [str(code) for code in access_request.roles.order_by("pk").values_list("role_id", flat=True)]


def request_state(access_request: AccessRequest) -> str:
    """The stored status, or "expired" for an open request past its expiry."""
    if access_request.status in OPEN_REQUEST_STATUSES and access_request.expires_at <= timezone.now():
        return "expired"
    return str(access_request.status)


def _payload(access_request: AccessRequest) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "request_id": str(access_request.public_id),
        "organization_id": str(access_request.organization.public_id),
        "kind": access_request.kind,
        "status": access_request.status,
    }
    if access_request.membership is not None:
        payload["user_id"] = str(access_request.membership.user.public_id)
    return payload


def _new_request(
    *,
    organization: Organization,
    kind: str,
    actor: Any,
    roles: Sequence[str] = (),
    membership: Membership | None = None,
    base_version: int | None = None,
    status_value: str = AccessRequest.Status.PENDING,
    **fields: Any,
) -> AccessRequest:
    """Inside the caller's transaction: open a request (audited, published). An expired open
    request of the same kind for the same member or address is closed first."""
    now = timezone.now()
    open_same = AccessRequest.objects.filter(organization=organization, kind=kind, status__in=OPEN_REQUEST_STATUSES)
    open_same = (
        open_same.filter(membership=membership) if membership is not None else open_same.filter(email=fields["email"])
    )
    for stale in open_same.filter(expires_at__lte=now).select_for_update():
        _close(stale, AccessRequest.Status.CANCELED, None, "Expired before a decision.")
    if open_same.filter(expires_at__gt=now).exists():
        raise ApiError(
            "request_pending",
            "A request like this is already waiting for a decision.",
            status.HTTP_409_CONFLICT,
        )
    access_request = AccessRequest.objects.create(
        organization=organization,
        kind=kind,
        status=status_value,
        requested_by=actor if getattr(actor, "is_authenticated", False) else None,
        membership=membership,
        base_version=base_version,
        expires_at=now + REQUEST_TTL,
        **fields,
    )
    AccessRequestRole.objects.bulk_create(AccessRequestRole(request=access_request, role_id=code) for code in roles)
    record(
        "access_request.created",
        actor=actor,
        target=("access_request", access_request.public_id),
        details={"organization": str(organization.public_id), "kind": kind, "roles": list(roles)},
    )
    payload = _payload(access_request)
    if roles:
        payload["roles"] = list(roles)
    if (requester := _actor_public_id(actor)) is not None:
        payload["requested_by"] = requester
    publish(
        events.ACCESS_REQUEST_CREATED,
        payload,
        aggregate=("access_request", access_request.public_id),
        organization_id=organization.public_id,
    )
    logger.info("Access request opened request=%s kind=%s", access_request.public_id, kind)
    return access_request


def _close(access_request: AccessRequest, status_value: str, actor: Any, note: str = "") -> None:
    """Inside the caller's transaction: record the request's outcome (audited, published)."""
    access_request.status = status_value
    if status_value not in OPEN_REQUEST_STATUSES:
        access_request.decided_by = actor if getattr(actor, "is_authenticated", False) else None
        access_request.decided_at = timezone.now()
        access_request.decision_note = note.strip()[:500]
        access_request.message = ""  # the invitation note is kept only until the decision
    access_request.save()
    action = "nominee_accepted" if status_value == AccessRequest.Status.PENDING else status_value
    record(
        f"access_request.{action}",
        actor=actor,
        target=("access_request", access_request.public_id),
        details={"kind": access_request.kind},
    )
    payload = _payload(access_request)
    if (decider := _actor_public_id(actor)) is not None:
        payload["decided_by"] = decider
    publish(
        events.ACCESS_REQUEST_DECIDED,
        payload,
        aggregate=("access_request", access_request.public_id),
        organization_id=access_request.organization.public_id,
    )


def _locked_request(organization: Organization, request_id: Any) -> AccessRequest:
    access_request = (
        AccessRequest.objects.select_for_update(of=("self",))
        .select_related("organization", "membership__user")
        .filter(organization=organization, public_id=request_id)
        .first()
    )
    if access_request is None:
        raise RecordGone()
    state = request_state(access_request)
    if state == "expired":
        raise ApiError("request_expired", "This request has expired. It can be made again.", status.HTTP_409_CONFLICT)
    if state not in OPEN_REQUEST_STATUSES:
        raise ApiError("request_closed", f"This request was already {state}.", status.HTTP_409_CONFLICT)
    return access_request


def _target_user_id(access_request: AccessRequest) -> int | None:
    return access_request.membership.user_id if access_request.membership is not None else None


def needs_second_owner(access_request: AccessRequest) -> bool:
    """Does this request wait for an owner other than the one who made it (D-058)?"""
    return access_request.kind != AccessRequest.Kind.ACCESS_REQUEST


def may_decide(access_request: AccessRequest, user: Any, grantor: Grantor) -> bool:
    """May `user` (holding `grantor`'s roles) approve or decline this request? Never their own
    request, nor one about themselves (separation of duties, D-058)."""
    user_id = getattr(user, "pk", None)
    if user_id is None or user_id in (access_request.requested_by_id, _target_user_id(access_request)):
        return False
    if access_request.status == AccessRequest.Status.AWAITING_NOMINEE:
        return False  # the nominee answers first
    if needs_second_owner(access_request):
        return grantor.is_owner
    roles = request_roles(access_request)
    return bool(roles) and set(roles) <= set(policies.grantable(grantor, roles))


def awaits_security(access_request: AccessRequest) -> bool:
    """No owner other than the requester and the member concerned can approve it: Security decides
    (`manage.py organizations approve-request` until the staff console, D-062)."""
    if not needs_second_owner(access_request):
        return False
    excluded = {access_request.requested_by_id, _target_user_id(access_request)}
    return not (_active_owner_ids(access_request.organization) - excluded)


def request_access(*, organization: Organization, actor: Any, roles: Sequence[str], reason: str = "") -> AccessRequest:
    """A member asks for one or more roles in the organization they act in; an owner or access
    administrator decides (D-058). Roles they already hold are left out."""
    codes = roles_for(organization, roles)
    if OWNER in codes:
        raise _validation_error("roles", "Ownership moves only by a transfer from an owner.")
    with transaction.atomic():
        membership = (
            _active(Membership.objects.select_for_update().filter(organization=organization, user=actor))
            .select_related("user", "organization")
            .first()
        )
        if membership is None:
            raise ApiError("permission_denied", "Only a member can ask for access.", status.HTTP_403_FORBIDDEN)
        held = set(roles_of(membership))
        wanted = [code for code in codes if code not in held]
        if not wanted:
            raise _validation_error("roles", "You already hold these roles.")
        return _new_request(
            organization=organization,
            kind=AccessRequest.Kind.ACCESS_REQUEST,
            actor=actor,
            roles=wanted,
            membership=membership,
            base_version=membership.version,
            reason=reason.strip(),
        )


def start_ownership_transfer(
    *, organization: Organization, membership_id: Any, actor: Any, stepped_up: bool = False
) -> AccessRequest:
    """An owner nominates a member to become owner in their place (needs membership.manage and
    ownership; step-up). The nominee accepts, then a second owner approves (D-058)."""
    with transaction.atomic():
        nominee = (
            _active(Membership.objects.select_for_update().filter(organization=organization, public_id=membership_id))
            .select_related("user", "organization")
            .first()
        )
        if nominee is None:
            raise RecordGone()
        if not grantor_of(organization, actor).is_owner:
            raise ApiError("permission_denied", "Only an owner can transfer ownership.", status.HTTP_403_FORBIDDEN)
        if nominee.user_id == actor.pk:
            raise ApiError("own_access", "You already own this organization.", status.HTTP_403_FORBIDDEN)
        if OWNER in roles_of(nominee):
            raise _validation_error("membership", "This member is already an owner.")
        if not stepped_up:
            raise _step_up_required()
        return _new_request(
            organization=organization,
            kind=AccessRequest.Kind.OWNERSHIP_TRANSFER,
            actor=actor,
            membership=nominee,
            base_version=nominee.version,
            status_value=AccessRequest.Status.AWAITING_NOMINEE,
        )


def accept_ownership(*, organization: Organization, request_id: Any, actor: Any) -> AccessRequest:
    """The nominee accepts an ownership transfer; it then waits for a second owner's approval."""
    with transaction.atomic():
        access_request = _locked_request(organization, request_id)
        if (
            access_request.kind != AccessRequest.Kind.OWNERSHIP_TRANSFER
            or access_request.status != AccessRequest.Status.AWAITING_NOMINEE
            or _target_user_id(access_request) != actor.pk
        ):
            raise ApiError("permission_denied", "Only the nominee can accept this transfer.", status.HTTP_403_FORBIDDEN)
        access_request.nominee_accepted_at = timezone.now()
        _close(access_request, AccessRequest.Status.PENDING, actor)
    return access_request


def approve_request(
    *,
    organization: Organization,
    request_id: Any,
    actor: Any,
    note: str = "",
    stepped_up: bool = False,
    operator: bool = False,
) -> AccessRequest:
    """Approve a request and apply it at once. A second owner approves privileged grants and
    ownership transfers (step-up); an owner or access administrator approves a member's request
    within their delegation (a privileged role then waits for a second owner in turn). Zoiko
    operators (`operator`) approve for Security when no owner can (D-062)."""
    with transaction.atomic():
        access_request = _locked_request(organization, request_id)
        grantor = grantor_of(organization, actor)
        if access_request.status == AccessRequest.Status.AWAITING_NOMINEE:
            raise ApiError("nominee_pending", "The nominee hasn't accepted yet.", status.HTTP_409_CONFLICT)
        if not operator and not may_decide(access_request, actor, grantor):
            raise ApiError(
                "not_approver",
                "Someone else must decide this: never the person who asked or the member concerned "
                "(a second owner for privileged roles and ownership).",
                status.HTTP_403_FORBIDDEN,
            )
        if not operator and needs_second_owner(access_request) and not stepped_up:
            raise _step_up_required()
        # A request that no longer applies is closed as canceled, with the reason as its note.
        _apply_request(access_request, actor, grantor, note, stepped_up=stepped_up or operator)
    return access_request


def _apply_request(access_request: AccessRequest, actor: Any, grantor: Grantor, note: str, *, stepped_up: bool) -> str:
    """Inside the caller's transaction: apply an approved request. Returns why it could not be
    applied ("" when it was): it is then closed as canceled, with that reason as its note."""
    organization = access_request.organization
    kind = access_request.kind
    if kind == AccessRequest.Kind.INVITATION:
        create_invitation(
            organization=organization,
            email=access_request.email,
            role=request_roles(access_request),
            invited_by=access_request.requested_by,
            name=access_request.name,
            message=access_request.message,
        )
        _close(access_request, AccessRequest.Status.APPROVED, actor, note)
        return ""

    membership = (
        _active(Membership.objects.select_for_update().filter(pk=access_request.membership_id)).first()
        if access_request.membership_id is not None
        else None
    )
    if membership is None or membership.version != access_request.base_version:
        why = "The member's access changed since this was requested. Ask for it again."
        _close(access_request, AccessRequest.Status.CANCELED, actor, why)
        return why

    if kind == AccessRequest.Kind.ROLE_CHANGE:
        _apply_roles(membership, request_roles(access_request), actor)
    elif kind == AccessRequest.Kind.ACCESS_REQUEST:
        previous = roles_of(membership)
        codes = [*previous, *(code for code in request_roles(access_request) if code not in previous)]
        if policies.needs_approval(grantor, previous, codes):
            # An owner approves a privileged role: it now waits for a second owner (D-058).
            if not stepped_up:
                raise _step_up_required()
            _close(access_request, AccessRequest.Status.APPROVED, actor, note or "Sent to a second owner for approval.")
            _new_request(
                organization=organization,
                kind=AccessRequest.Kind.ROLE_CHANGE,
                actor=actor,
                roles=codes,
                membership=membership,
                base_version=membership.version,
            )
            return ""
        _apply_roles(membership, codes, actor)
    elif kind == AccessRequest.Kind.OWNERSHIP_TRANSFER:
        nominator = (
            _active(
                Membership.objects.select_for_update().filter(
                    organization=organization, user_id=access_request.requested_by_id
                )
            ).first()
            if access_request.requested_by_id is not None
            else None
        )
        if nominator is None or OWNER not in roles_of(nominator):
            why = "The owner who started this transfer no longer owns the organization."
            _close(access_request, AccessRequest.Status.CANCELED, actor, why)
            return why
        _apply_roles(membership, [*roles_of(membership), OWNER], actor)
        remaining = [code for code in roles_of(nominator) if code != OWNER] or [policies.VIEWER]
        _apply_roles(nominator, remaining, actor)
    _close(access_request, AccessRequest.Status.APPROVED, actor, note)
    logger.info("Access request approved request=%s kind=%s", access_request.public_id, kind)
    return ""


def decline_request(
    *, organization: Organization, request_id: Any, actor: Any, note: str = "", operator: bool = False
) -> AccessRequest:
    """Decline a request: anyone who may approve it, or the nominee of an ownership transfer."""
    with transaction.atomic():
        access_request = _locked_request(organization, request_id)
        nominee = access_request.kind == AccessRequest.Kind.OWNERSHIP_TRANSFER and _target_user_id(
            access_request
        ) == getattr(actor, "pk", None)
        if not (operator or nominee or may_decide(access_request, actor, grantor_of(organization, actor))):
            raise ApiError("not_approver", "You can't decide this request.", status.HTTP_403_FORBIDDEN)
        _close(access_request, AccessRequest.Status.DECLINED, actor, note)
    return access_request


def cancel_request(*, organization: Organization, request_id: Any, actor: Any) -> AccessRequest:
    """The person who made a request withdraws it."""
    with transaction.atomic():
        access_request = _locked_request(organization, request_id)
        if access_request.requested_by_id != getattr(actor, "pk", None):
            raise ApiError(
                "permission_denied", "Only the person who made this request can withdraw it.", status.HTTP_403_FORBIDDEN
            )
        _close(access_request, AccessRequest.Status.CANCELED, actor)
    return access_request
