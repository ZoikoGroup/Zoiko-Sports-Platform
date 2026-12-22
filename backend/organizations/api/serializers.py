"""Request and response shapes of the organizations API (invitations, Team & Access)."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from platform_core.concurrency import VersionField

from ..models import Organization


class RoleSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="Role code from the catalogue, e.g. venue_lead.")
    name = serializers.CharField()


INVITATION_STATES = [
    ("pending", "Can be accepted."),
    ("expired", "Past its expiry; ask for a new invitation."),
    ("accepted", "Already used."),
]


class InvitationTokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128, trim_whitespace=True, help_text="The token from the emailed link.")


class InvitationOrganizationSerializer(serializers.Serializer):
    name = serializers.CharField()
    kind = serializers.ChoiceField(choices=Organization.Kind.choices)


class InvitationPreviewSerializer(serializers.Serializer):
    organization = InvitationOrganizationSerializer()
    account_type = serializers.CharField(help_text="The workspace the invitation opens: organization, venue or club.")
    role = serializers.CharField()
    role_name = serializers.CharField(help_text="The role's display name from the catalogue.")
    email = serializers.CharField(help_text="The invited address, partly masked.")
    expires_at = serializers.DateTimeField()
    state = serializers.ChoiceField(choices=INVITATION_STATES)


def mask_email(email: str) -> str:
    """o*****@example.com: enough to recognise the address, not to harvest it."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}{'*' * max(len(local) - 1, 3)}@{domain}"


# --- Team & Access (P12.16) -----------------------------------------------------

TEAM_ENTRY_KINDS = [
    ("member", "A member of the organization."),
    ("invitation", "Someone invited who has not joined yet."),
]

TEAM_STATUSES = [
    ("active", "A member with access."),
    ("suspended", "A member whose access is paused."),
    ("revoked", "A member whose access was ended (only in the answer to a removal)."),
    ("invited", "Invited; access starts once the invitation is accepted."),
]


class TeamEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The membership's ID, or the invitation's for kind invitation.")
    kind = serializers.ChoiceField(choices=TEAM_ENTRY_KINDS)
    name = serializers.CharField(help_text="Empty for an invitation sent without a name.")
    email = serializers.CharField()
    role = serializers.CharField(help_text="The primary role's code from the catalogue.")
    role_name = serializers.CharField()
    roles = serializers.SerializerMethodField(help_text="Every role held, primary first (D-058).")
    status = serializers.ChoiceField(choices=TEAM_STATUSES)
    expires_at = serializers.DateTimeField(
        allow_null=True, help_text="A member's access end (null: none), or when an invitation expires."
    )
    version = serializers.IntegerField(
        allow_null=True, help_text="A member's version, stated by edits; null for invitations."
    )

    @extend_schema_field(RoleSerializer(many=True))
    def get_roles(self, entry: Any) -> list[dict[str, str]]:
        return [{"code": code, "name": name} for code, name in entry.roles]


class InviteInputSerializer(serializers.Serializer):
    email = serializers.CharField(
        max_length=254, help_text="Where the invitation is sent; only this address can accept it."
    )
    role = serializers.CharField(max_length=60, help_text="A role the organization offers that does not manage access.")
    name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    message = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
        default="",
        help_text="A note quoted in the email; not stored.",
    )


class MemberRoleInputSerializer(serializers.Serializer):
    role = serializers.CharField(
        max_length=60, required=False, help_text="The new role (one that does not manage access); or send `roles`."
    )
    roles = serializers.ListField(
        child=serializers.CharField(max_length=60),
        required=False,
        min_length=1,
        max_length=11,
        help_text="Every role the member should hold, primary first (D-058); none may manage access.",
    )
    version = VersionField()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if ("role" in attrs) == ("roles" in attrs):
            raise serializers.ValidationError({"role": ["Send either role or roles."]})
        return {"role": attrs.get("roles") or attrs["role"], "version": attrs["version"]}


class MemberRemoveInputSerializer(serializers.Serializer):
    version = VersionField()
