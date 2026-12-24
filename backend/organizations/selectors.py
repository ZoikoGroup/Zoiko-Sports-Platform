"""Read-only queries of the organizations module (the public read interface).

Workspace contexts are resolved here. A context exists only while:
- the account is active;
- for an organization workspace: the membership is ACTIVE, inside its validity
  window, and the organization is ACTIVE (verified, not suspended);
- for the Individual workspace: the account has an individual profile.

The sign-in tile, a stored session value or a client-supplied ID never creates
a context; they can only select one of these.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import Q, QuerySet
from django.utils import timezone

from platform_core.workspace import INDIVIDUAL_CONTEXT_ID, WorkspaceContext

# The documented shape of request rows, for other modules' API schemas (the Team & Access screen).
from .api.serializers import AccessRequestSerializer  # noqa: F401
from .models import OPEN_REQUEST_STATUSES, AccessRequest, Invitation, Membership, MembershipRole, Organization
from .tokens import hash_token

# Organization kind -> workspace (accounts.models.AccountType values).
KIND_TO_ACCOUNT_TYPE = {
    Organization.Kind.ORGANIZER: "organization",
    Organization.Kind.VENUE: "venue",
    Organization.Kind.CLUB: "club",
}
INDIVIDUAL_ACCOUNT_TYPE = "individual"
# Display order of contexts: the sign-in page's tile order, then organization name.
ACCOUNT_TYPE_ORDER = ("organization", "venue", "club", INDIVIDUAL_ACCOUNT_TYPE)

INDIVIDUAL_CONTEXT = WorkspaceContext(id=INDIVIDUAL_CONTEXT_ID, account_type=INDIVIDUAL_ACCOUNT_TYPE)


def _granting_memberships() -> QuerySet[Membership]:
    """Memberships that grant a workspace right now: active, inside their window, organization active."""
    now = timezone.now()
    return (
        Membership.objects.filter(status=Membership.Status.ACTIVE, organization__status=Organization.Status.ACTIVE)
        .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=now))
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=now))
    )


def _with_roles(memberships: QuerySet[Membership]) -> QuerySet[Membership]:
    """Memberships with their primary role and every role they hold, in the same query."""
    return memberships.select_related("role").annotate(
        held_codes=ArrayAgg("roles__role_id", ordering="roles__id"),
        held_names=ArrayAgg("roles__role__name", ordering="roles__id"),
    )


def held_roles(membership: Membership) -> list[tuple[str, str]]:
    """(code, name) of every role the member holds, primary first (D-058).

    Reads the annotation of _with_roles() when present, else queries the rows.
    """
    codes: list[Any] | None = getattr(membership, "held_codes", None)
    names: list[Any] = getattr(membership, "held_names", [])
    if codes is not None:
        pairs = list(zip(codes, names, strict=True))
    else:
        pairs = list(membership.roles.order_by("pk").values_list("role_id", "role__name"))
    primary = str(membership.role_id)
    held = [(primary, membership.role.name)]
    held += [(str(code), str(name)) for code, name in pairs if code is not None and str(code) != primary]
    return held


def active_memberships(user: Any) -> QuerySet[Membership]:
    """Memberships that currently grant a workspace (one query with their organization and roles)."""
    return _with_roles(_granting_memberships().select_related("organization").filter(user=user))


def members_with_roles(organization_public_id: str | UUID, roles: list[str]) -> list[int]:
    """Internal IDs of the active accounts whose membership of this organization grants a workspace
    now and holds one of these roles (consumers deciding who to tell; never exposed in the API)."""
    try:
        organization = UUID(str(organization_public_id))
    except ValueError:
        return []
    # One row per matching role: a member holding several of them is counted once.
    return sorted(
        set(
            _granting_memberships()
            .filter(organization__public_id=organization, roles__role_id__in=roles, user__is_active=True)
            .values_list("user_id", flat=True)
        )
    )


def current_roles(user_id: int, organization_public_id: str | UUID) -> tuple[str, ...]:
    """The roles an account acts with in this organization right now; empty without access
    (consumers re-check before sending)."""
    try:
        organization = UUID(str(organization_public_id))
    except ValueError:
        return ()
    codes = (
        MembershipRole.objects.filter(
            membership__in=_granting_memberships().filter(
                user_id=user_id, user__is_active=True, organization__public_id=organization
            )
        )
        .order_by("pk")
        .values_list("role_id", flat=True)
    )
    return tuple(str(code) for code in codes)


def _membership_context(membership: Membership) -> WorkspaceContext:
    organization = membership.organization
    held = held_roles(membership)
    return WorkspaceContext(
        id=str(organization.public_id),
        account_type=KIND_TO_ACCOUNT_TYPE[Organization.Kind(organization.kind)],
        organization_id=organization.pk,
        organization_public_id=organization.public_id,
        organization_name=organization.name,
        organization_kind=organization.kind,
        role=membership.role_id,
        role_name=membership.role.name,
        roles=tuple(code for code, _ in held),
        role_names=tuple(name for _, name in held),
    )


def _sort_key(context: WorkspaceContext) -> tuple[int, str, str]:
    return ACCOUNT_TYPE_ORDER.index(context.account_type), context.organization_name.casefold(), context.id


def eligible_contexts(user: Any) -> list[WorkspaceContext]:
    """Every workspace context the user may act in right now, in display order."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return []
    contexts = [_membership_context(m) for m in active_memberships(user)]
    if user.has_individual_profile:
        contexts.append(INDIVIDUAL_CONTEXT)
    return sorted(contexts, key=_sort_key)


def find_context(user: Any, context_id: str) -> WorkspaceContext | None:
    """The context with this ID if the user may act in it right now, else None (one query at most)."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return None
    if context_id == INDIVIDUAL_CONTEXT_ID:
        return INDIVIDUAL_CONTEXT if user.has_individual_profile else None
    try:
        organization_public_id = UUID(context_id)
    except (TypeError, ValueError, AttributeError):
        return None
    membership = active_memberships(user).filter(organization__public_id=organization_public_id).first()
    return _membership_context(membership) if membership is not None else None


def invitation_for_token(token: str) -> Invitation | None:
    """The invitation an emailed token belongs to (looked up by its hash), or None."""
    if not token:
        return None
    return Invitation.objects.select_related("organization", "role").filter(token_hash=hash_token(token)).first()


def organization_names(public_ids: list[str]) -> dict[str, str]:
    """Display names by organization public UUID (as strings); unknown IDs are left out."""
    valid = []
    for value in public_ids:
        try:
            valid.append(UUID(str(value)))
        except ValueError:
            continue
    rows = Organization.objects.filter(public_id__in=valid).values_list("public_id", "name")
    return {str(public_id): name for public_id, name in rows}


def acting_organization(context: WorkspaceContext | None) -> Organization | None:
    """The organization a workspace context acts for; None for the Individual workspace or no context.

    The context was verified against an active membership on this request (accounts.middleware), so
    other modules pass the result to their services instead of importing this module's models.
    """
    if context is None or context.organization_id is None:
        return None
    return Organization.objects.filter(pk=context.organization_id).first()


def organization_by_public_id(public_id: UUID) -> Organization | None:
    """An organization by its public UUID, whatever its kind or status (callers' services check both)."""
    return Organization.objects.filter(public_id=public_id).first()


def active_venues(search: str = "") -> QuerySet[Organization]:
    """Active venue organizations whose name contains `search`, the choices for hosting an event.

    Assumption until company decision C01 (D-047): a venue is an organization, and any active venue
    organization may be chosen. C01 may add organizer-owned reference venues without an account.
    """
    venues = Organization.objects.filter(kind=Organization.Kind.VENUE, status=Organization.Status.ACTIVE)
    if search:
        venues = venues.filter(name__icontains=search)
    return venues


# --- Team & Access (P12.16) -----------------------------------------------------


@dataclass(frozen=True)
class TeamEntry:
    """One row of an organization's team: a member, or a person invited but not joined yet."""

    id: UUID  # the membership's or the invitation's public ID
    kind: str  # "member" or "invitation"
    name: str
    email: str
    role: str  # the primary role
    role_name: str
    status: str  # "active", "suspended" or "invited"
    expires_at: datetime | None  # a member's access end, or when an invitation expires
    version: int | None  # a member's version (edits state it); None for invitations
    is_viewer: bool  # the signed-in person's own membership
    roles: tuple[tuple[str, str], ...] = ()  # (code, name) of every role held, primary first


def member_entry(membership: Membership, viewer: Any = None) -> TeamEntry:
    return TeamEntry(
        id=membership.public_id,
        kind="member",
        name=membership.user.full_name,
        email=membership.user.email,
        role=membership.role_id,
        role_name=membership.role.name,
        status=str(membership.status),
        expires_at=membership.valid_to,
        version=membership.version,
        is_viewer=membership.user_id == getattr(viewer, "pk", None),
        roles=tuple(held_roles(membership)),
    )


def invitation_entry(invitation: Invitation) -> TeamEntry:
    rows = list(invitation.roles.order_by("pk").values_list("role_id", "role__name"))
    primary = (str(invitation.role_id), invitation.role.name)
    roles = (primary, *((str(code), str(name)) for code, name in rows if str(code) != primary[0]))
    return TeamEntry(
        id=invitation.public_id,
        kind="invitation",
        name=invitation.name,
        email=invitation.email,
        role=invitation.role_id,
        role_name=invitation.role.name,
        status="invited",
        expires_at=invitation.expires_at,
        version=None,
        is_viewer=False,
        roles=roles,
    )


def team(organization: Organization, viewer: Any = None) -> list[TeamEntry]:
    """Current members (active or suspended) by name, then open invitations, newest first.

    Removed members and invitations that were used, withdrawn or have expired are left out.
    """
    members = _with_roles(
        Membership.objects.filter(organization=organization)
        .exclude(status=Membership.Status.REVOKED)
        .select_related("user")
        .order_by("user__full_name", "user__email", "id")
    )
    invitations = (
        Invitation.objects.filter(
            organization=organization, status=Invitation.Status.PENDING, expires_at__gt=timezone.now()
        )
        .select_related("role")
        .order_by("-created_at", "-id")
    )
    return [member_entry(m, viewer) for m in members] + [invitation_entry(i) for i in invitations]


# --- Access requests (P12.3, D-058) ---------------------------------------------


@dataclass(frozen=True)
class RequestEntry:
    """One open access request, as the signed-in member sees it."""

    id: UUID
    kind: str  # role_change, invitation, access_request or ownership_transfer
    status: str  # awaiting_nominee or pending
    person: str  # the member concerned, or the invited address
    email: str
    roles: tuple[tuple[str, str], ...]  # (code, name), primary first
    requested_by: str
    reason: str
    decision_note: str
    created_at: datetime
    expires_at: datetime
    awaits_security: bool  # no owner can approve it; Zoiko decides for Security (D-062)
    can_decide: bool
    can_accept: bool
    can_cancel: bool


def request_entry(row: AccessRequest, viewer: Any, grantor: Any = None) -> RequestEntry:
    """One request as `viewer` sees it (`grantor`: the viewer's roles, when already loaded)."""
    from . import services  # the decision rules live with the writes

    grantor = grantor if grantor is not None else services.grantor_of(row.organization, viewer)
    member = row.membership.user if row.membership is not None else None
    viewer_id = getattr(viewer, "pk", None)
    requester = row.requested_by
    return RequestEntry(
        id=row.public_id,
        kind=row.kind,
        status=services.request_state(row),
        person=(member.full_name or member.email) if member else (row.name or row.email),
        email=member.email if member else row.email,
        roles=tuple((str(r.role_id), r.role.name) for r in sorted(row.roles.all(), key=lambda r: r.pk)),
        requested_by=(requester.full_name or requester.email) if requester else "Zoiko",
        reason=row.reason,
        decision_note=row.decision_note,
        created_at=row.created_at,
        expires_at=row.expires_at,
        awaits_security=services.awaits_security(row),
        can_decide=services.may_decide(row, viewer, grantor),
        can_accept=(
            row.status == AccessRequest.Status.AWAITING_NOMINEE and member is not None and member.pk == viewer_id
        ),
        can_cancel=row.requested_by_id is not None and row.requested_by_id == viewer_id,
    )


@dataclass(frozen=True)
class RequestParties:
    """Who an access request concerns, for consumers deciding who to tell (notifications).

    Internal account IDs, never exposed in the API. Names only, never addresses or the
    requester's reason (Doc 04 §07: no private notes in notices).
    """

    kind: str
    status: str  # the stored status, or "expired"
    is_open: bool
    organization: str  # the organization's name
    requester_id: int | None
    requester: str  # display name; "Zoiko Security" when an operator acted
    member_id: int | None  # the member concerned (none for an invitation)
    person: str  # the member's name, or the invited person's name
    roles: tuple[str, ...]  # role names, primary first
    decided_by_id: int | None
    decided_by: str  # display name; "Zoiko Security" when an operator or the system decided
    decider_ids: tuple[int, ...]  # who may approve or decline it now (empty once it is closed)


def _display_name(user: Any, fallback: str) -> str:
    return (user.full_name or fallback) if user is not None else fallback


def request_parties(request_public_id: str | UUID) -> RequestParties | None:
    """The people an access request concerns, or None for an unknown request."""
    from . import policies, services  # the decision rules live with the writes

    try:
        public_id = UUID(str(request_public_id))
    except ValueError:
        return None
    row = (
        AccessRequest.objects.select_related("organization", "membership__user", "requested_by", "decided_by")
        .prefetch_related("roles__role")
        .filter(public_id=public_id)
        .first()
    )
    if row is None:
        return None
    state = services.request_state(row)
    is_open = state in OPEN_REQUEST_STATUSES
    deciders: list[int] = []
    if is_open:
        members = _with_roles(
            _granting_memberships().filter(organization=row.organization, user__is_active=True).select_related("user")
        )
        for membership in members:
            codes: list[Any] = getattr(membership, "held_codes", None) or []
            grantor = policies.Grantor(frozenset(str(code) for code in codes if code is not None))
            if services.may_decide(row, membership.user, grantor):
                deciders.append(membership.user_id)
    member = row.membership.user if row.membership is not None else None
    return RequestParties(
        kind=row.kind,
        status=state,
        is_open=is_open,
        organization=row.organization.name,
        requester_id=row.requested_by_id,
        requester=_display_name(row.requested_by, "Zoiko Security"),
        member_id=member.pk if member is not None else None,
        person=_display_name(member, "a member") if member is not None else (row.name or "a new member"),
        roles=tuple(r.role.name for r in sorted(row.roles.all(), key=lambda r: r.pk)),
        decided_by_id=row.decided_by_id,
        decided_by=_display_name(row.decided_by, "Zoiko Security"),
        decider_ids=tuple(sorted(set(deciders))),
    )


def open_requests(organization: Organization, viewer: Any) -> list[RequestEntry]:
    """Open, unexpired requests of the organization, oldest first, with what `viewer` may do."""
    from . import services

    grantor = services.grantor_of(organization, viewer)
    rows = (
        AccessRequest.objects.filter(
            organization=organization, status__in=OPEN_REQUEST_STATUSES, expires_at__gt=timezone.now()
        )
        .select_related("organization", "membership__user", "requested_by")
        .prefetch_related("roles__role")
        .order_by("created_at", "id")
    )
    return [request_entry(row, viewer, grantor) for row in rows]
