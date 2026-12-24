"""Tables of the organizations module: organizations, memberships and invitations.

Organizations and memberships moved here from `accounts` in P2 (migration
accounts 0003 renamed the tables; rows and primary keys are unchanged).

- Organization: a legally distinct party (organizer, venue operator or club).
  New organizations start PENDING and grant nothing until Zoiko verifies them.
- Membership: a person's place in one organization. Only an ACTIVE membership in
  an ACTIVE organization, inside its validity window, yields a workspace context.
  Membership never implies access to an event (that is event participation).
- MembershipRole: the roles (from the access catalogue) a member holds; one or more (D-058).
- Invitation: the only way to join an organization. The emailed token is stored
  as a SHA-256 hash; it is single-use and expires. InvitationRole: the roles it gives.
- AccessRequest: an access change waiting for someone else's decision (privileged grants,
  members asking for a role, ownership transfers; P12.3, D-058). AccessRequestRole: its roles.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from platform_core.models import PlatformModel

# Choice sets live at module level so each model's Meta can turn them into database
# CHECK constraints; the models expose them as Organization.Kind, Membership.Status, …


class OrganizationKind(models.TextChoices):
    ORGANIZER = "organizer", "Competition organizer"
    VENUE = "venue", "Venue operator"
    CLUB = "club", "Team / club"


class OrganizationStatus(models.TextChoices):
    PENDING = "pending", "Pending verification"
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"


class MembershipStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    REVOKED = "revoked", "Revoked"


class InvitationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    REVOKED = "revoked", "Revoked"


class Organization(PlatformModel):
    """A legally distinct party. Membership never implies access to an event."""

    Kind = OrganizationKind
    Status = OrganizationStatus

    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    jurisdiction = models.CharField(max_length=8, blank=True, help_text="ISO 3166 country/subdivision code")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        # The database refuses values the application would never write (D-046).
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=OrganizationKind.values), name="organization_kind_valid"),
            models.CheckConstraint(condition=Q(status__in=OrganizationStatus.values), name="organization_status_valid"),
            # An active organization has been verified (reinstating never activates an unverified one).
            models.CheckConstraint(
                condition=~Q(status="active") | Q(verified_at__isnull=False), name="organization_active_is_verified"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Membership(PlatformModel):
    Status = MembershipStatus

    # No separate index on user: unique_membership (user, organization) already starts with it.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships", db_index=False
    )
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    # A role from the catalogue (access.Role), stored by its code: `role_id` is the code.
    # Not indexed: nothing looks memberships up by role (the foreign key still guards it).
    role = models.ForeignKey(
        "access.Role",
        to_field="code",
        db_column="role",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_to = models.DateTimeField(null=True, blank=True)
    # Raised by every change (services), so an edit based on an older read answers 409 (D-046, P12.16).
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="unique_membership"),
            models.CheckConstraint(condition=Q(status__in=MembershipStatus.values), name="membership_status_valid"),
            models.CheckConstraint(
                condition=Q(valid_from__isnull=True) | Q(valid_to__isnull=True) | Q(valid_to__gt=F("valid_from")),
                name="membership_validity_window_ordered",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organization} ({self.role_id})"


class MembershipRole(models.Model):
    """One role a member holds (P12.3, D-058): a member gets the union of their roles' permissions.

    `Membership.role` stays the primary role (display, audit, event payloads) and is always one
    of these rows; the services write both in the same transaction.
    """

    # No separate index on membership: unique_membership_role (membership, role) already starts with it.
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="roles", db_index=False)
    role = models.ForeignKey(
        "access.Role",
        to_field="code",
        db_column="role",
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["membership", "role"], name="unique_membership_role")]

    def __str__(self) -> str:
        return f"{self.membership_id} → {self.role_id}"


class Invitation(PlatformModel):
    Status = InvitationStatus

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    # Lower-cased; the invitation can be accepted only by the account with this address.
    email = models.EmailField()
    # How the inviter named the person (optional; shown until they accept).
    name = models.CharField(max_length=120, blank=True)
    role = models.ForeignKey(
        "access.Role",
        to_field="code",
        db_column="role",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
    )
    # SHA-256 of the emailed token (hex). The token itself is never stored.
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            # Re-inviting replaces the earlier pending invitation (services.create_invitation).
            models.UniqueConstraint(
                fields=["organization", "email"],
                condition=models.Q(status="pending"),
                name="one_pending_invitation_per_email",
            ),
            models.CheckConstraint(condition=Q(status__in=InvitationStatus.values), name="invitation_status_valid"),
            models.CheckConstraint(condition=Q(email=Lower("email")), name="invitation_email_lowercase"),
            # Each final state records when it was reached.
            models.CheckConstraint(
                condition=~Q(status="accepted") | Q(accepted_at__isnull=False), name="invitation_accepted_has_time"
            ),
            models.CheckConstraint(
                condition=~Q(status="revoked") | Q(revoked_at__isnull=False), name="invitation_revoked_has_time"
            ),
        ]

    def __str__(self) -> str:
        return f"Invitation to {self.organization} ({self.role_id}, {self.status})"


class InvitationRole(models.Model):
    """One role an invitation gives (P12.3, D-058). `Invitation.role` stays the primary role and is
    always one of these rows; invitations created before P12.3 have only their primary role."""

    # No separate index on invitation: unique_invitation_role (invitation, role) already starts with it.
    invitation = models.ForeignKey(Invitation, on_delete=models.CASCADE, related_name="roles", db_index=False)
    role = models.ForeignKey(
        "access.Role",
        to_field="code",
        db_column="role",
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["invitation", "role"], name="unique_invitation_role")]

    def __str__(self) -> str:
        return f"{self.invitation_id} → {self.role_id}"


class AccessRequestKind(models.TextChoices):
    ROLE_CHANGE = "role_change", "Privileged role change awaiting a second owner"
    INVITATION = "invitation", "Invitation with a privileged role awaiting a second owner"
    ACCESS_REQUEST = "access_request", "A member asks for a role"
    OWNERSHIP_TRANSFER = "ownership_transfer", "An owner hands ownership to another member"


class AccessRequestStatus(models.TextChoices):
    AWAITING_NOMINEE = "awaiting_nominee", "Awaiting the nominee's acceptance"
    PENDING = "pending", "Awaiting a decision"
    APPROVED = "approved", "Approved"
    DECLINED = "declined", "Declined"
    CANCELED = "canceled", "Canceled"


OPEN_REQUEST_STATUSES = (AccessRequestStatus.AWAITING_NOMINEE, AccessRequestStatus.PENDING)


class AccessRequest(PlatformModel):
    """A change to who has access that waits for someone else's decision (P12.3, D-058, D-062).

    - role_change / invitation: an owner gives a privileged role (access admin, schedule reviewer,
      readiness reviewer, venue lead, event lead); a second owner, or Security when there is none,
      approves it. Nothing changes until then.
    - access_request: a member asks for a role; an owner or access administrator decides.
    - ownership_transfer: an owner nominates a member; the nominee accepts, then a second owner
      approves and ownership moves at once.

    Expiry is evaluated, not stored (like invitations). The requested roles are AccessRequestRole
    rows, primary first.
    """

    Kind = AccessRequestKind
    Status = AccessRequestStatus

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="access_requests")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # The member concerned: the one whose roles change, who asks, or the ownership nominee.
    membership = models.ForeignKey(
        Membership, null=True, blank=True, on_delete=models.CASCADE, related_name="access_requests"
    )
    # The member's version when it was requested: a role change applies only to that version.
    base_version = models.PositiveIntegerField(null=True, blank=True)
    # An invitation awaiting approval: where it goes, how the inviter named the person, and their
    # note for the email (kept only until the request is decided).
    email = models.EmailField(blank=True)
    name = models.CharField(max_length=120, blank=True)
    message = models.CharField(max_length=500, blank=True)
    # Why a member asks for a role.
    reason = models.CharField(max_length=500, blank=True)
    expires_at = models.DateTimeField()
    nominee_accepted_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=AccessRequestKind.values), name="access_request_kind_valid"),
            models.CheckConstraint(
                condition=Q(status__in=AccessRequestStatus.values), name="access_request_status_valid"
            ),
            # Only an ownership transfer waits for its nominee.
            models.CheckConstraint(
                condition=~Q(status="awaiting_nominee") | Q(kind="ownership_transfer"),
                name="access_request_nominee_only_for_transfer",
            ),
            # An invitation request names its address; every other kind names its member.
            models.CheckConstraint(
                condition=~Q(kind="invitation") | ~Q(email=""), name="access_request_invitation_has_email"
            ),
            models.CheckConstraint(
                condition=Q(kind="invitation") | Q(membership__isnull=False),
                name="access_request_names_member",
            ),
            models.CheckConstraint(condition=Q(email=Lower("email")), name="access_request_email_lowercase"),
            # Each final state records when it was reached.
            models.CheckConstraint(
                condition=Q(status__in=[s.value for s in OPEN_REQUEST_STATUSES]) | Q(decided_at__isnull=False),
                name="access_request_decided_has_time",
            ),
            # One open request of a kind per member, and one open invitation request per address.
            models.UniqueConstraint(
                fields=["membership", "kind"],
                condition=Q(status__in=[s.value for s in OPEN_REQUEST_STATUSES]),
                name="one_open_access_request_per_member",
            ),
            models.UniqueConstraint(
                fields=["organization", "email"],
                condition=Q(kind="invitation", status__in=[s.value for s in OPEN_REQUEST_STATUSES]),
                name="one_open_invitation_request_per_email",
            ),
        ]
        indexes = [models.Index(fields=["organization", "status"], name="access_request_org_status")]

    def __str__(self) -> str:
        return f"{self.kind} in {self.organization} ({self.status})"


class AccessRequestRole(models.Model):
    """One role an access request asks for, in order (the first is the primary)."""

    # No separate index on request: unique_access_request_role (request, role) already starts with it.
    request = models.ForeignKey(AccessRequest, on_delete=models.CASCADE, related_name="roles", db_index=False)
    role = models.ForeignKey(
        "access.Role",
        to_field="code",
        db_column="role",
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "role"], name="unique_access_request_role")]

    def __str__(self) -> str:
        return f"{self.request_id} → {self.role_id}"
