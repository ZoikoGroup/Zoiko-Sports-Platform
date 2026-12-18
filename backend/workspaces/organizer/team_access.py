"""Screen endpoint of the Team & Access page: GET /api/v1/organizer/team-access/ (P12.16).

One read fills the page: the acting organization's members and open invitations, its
roles as permission groups (a role is the set of permissions its members get), and the
roles the signed-in member may give. Built from organizations and access selectors;
the writes are the organizations module's endpoints (/api/v1/invitations/,
/api/v1/memberships/).

Not filled yet, by design: access requests and reviews (approvals wait for company
decision C03), so `requests` is empty and `summary.reviews_due` is null; grants cover the
whole organization (no competition or region scope yet).
"""

from collections import Counter
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from access.selectors import assignable_roles, can, role_names
from organizations import selectors as organizations
from organizations.services import delegable_roles, manages_access
from platform_core.authorization import RequirePermission, deny
from platform_core.openapi import error_responses
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

VIEW_PERMISSION = "membership.view"
MEMBER_STATUSES = ["active", "suspended", "invited"]


class TeamRoleSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class TeamSummarySerializer(serializers.Serializer):
    members = serializers.IntegerField(help_text="Members, active or suspended (not invitations).")
    pending_invitations = serializers.IntegerField(help_text="Invitations not accepted, withdrawn or expired.")
    reviews_due = serializers.IntegerField(allow_null=True, help_text="Null: access reviews are not built yet (C03).")
    groups = serializers.IntegerField(help_text="Roles listed under `groups`.")


class TeamMemberSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The membership's ID, or the invitation's for kind invitation.")
    kind = serializers.ChoiceField(choices=["member", "invitation"], help_text="Same values as TeamEntry.kind.")
    name = serializers.CharField(help_text="Empty for an invitation sent without a name.")
    email = serializers.CharField()
    role = TeamRoleSerializer(help_text="The primary role.")
    roles = TeamRoleSerializer(many=True, help_text="Every role held, primary first (D-058).")
    status = serializers.ChoiceField(choices=MEMBER_STATUSES)
    expires_at = serializers.DateTimeField(
        allow_null=True, help_text="A member's access end (null: none), or when an invitation expires."
    )
    version = serializers.IntegerField(
        allow_null=True, help_text="State it when changing the member; null for invitations."
    )
    is_you = serializers.BooleanField(help_text="The signed-in person's own membership.")
    manageable = serializers.BooleanField(
        help_text=(
            "The signed-in member may change this row: their role grants membership.manage (invitation.manage "
            "for invitations), it is not their own, and none of the member's roles manages access (D-053)."
        )
    )


class TeamGroupSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="The role's code.")
    name = serializers.CharField()
    description = serializers.CharField()
    members = serializers.IntegerField(help_text="Active members holding this role (a member may hold several).")


class TeamAccessScreenSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    organization = serializers.CharField()
    summary = TeamSummarySerializer()
    members = TeamMemberSerializer(many=True, help_text="Members by name, then open invitations, newest first.")
    requests = serializers.ListField(
        child=serializers.DictField(), help_text="Always empty until access requests exist (C03)."
    )
    groups = TeamGroupSerializer(
        many=True, help_text="The roles offered for the organization, plus any role a member holds."
    )
    assignable_roles = TeamRoleSerializer(
        many=True,
        help_text="Roles the signed-in member may give; empty without membership.manage or invitation.manage.",
    )


class TeamAccessScreenView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(VIEW_PERMISSION)]

    @extend_schema(
        tags=["organizer"],
        summary="Team & Access page",
        description=(
            "The acting organization's members and open invitations, its roles as permission groups and the "
            "roles the signed-in member may give, from one read. Each row says whether the signed-in member "
            "may change it (`manageable`). Access requests and reviews are not built yet: `requests` is empty "
            "and `summary.reviews_due` is null. Needs an organization workspace whose role grants "
            "`membership.view`."
        ),
        responses={200: TeamAccessScreenSerializer, **error_responses(401, 403)},
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        organization = organizations.acting_organization(context)
        if organization is None:
            deny(visible=True)
        may_manage = can(context, "membership.manage")
        may_invite = can(context, "invitation.manage")
        entries = organizations.team(organization, request.user)

        def manageable(entry: organizations.TeamEntry) -> bool:
            if entry.kind == "invitation":
                return may_invite
            return may_manage and not entry.is_viewer and not manages_access([code for code, _ in entry.roles])

        members = [entry for entry in entries if entry.kind == "member"]
        active = Counter(code for entry in members if entry.status == "active" for code, _ in entry.roles)
        offered = {role.code: role for role in assignable_roles(organization.kind)}
        held = sorted(set(active) - offered.keys())
        held_names = role_names(held)
        groups: list[dict[str, Any]] = [
            {"id": code, "name": role.name, "description": role.description, "members": active[code]}
            for code, role in offered.items()
        ] + [
            {"id": code, "name": held_names.get(code, code), "description": "", "members": active[code]}
            for code in held
        ]
        data = {
            "generated_at": timezone.now(),
            "organization": organization.name,
            "summary": {
                "members": len(members),
                "pending_invitations": len(entries) - len(members),
                "reviews_due": None,
                "groups": len(groups),
            },
            "members": [
                {
                    **vars(entry),
                    "role": {"code": entry.role, "name": entry.role_name},
                    "roles": [{"code": code, "name": name} for code, name in entry.roles],
                    "is_you": entry.is_viewer,
                    "manageable": manageable(entry),
                }
                for entry in entries
            ],
            "requests": [],
            "groups": groups,
            "assignable_roles": (
                [{"code": role.code, "name": role.name} for role in delegable_roles(organization)]
                if may_manage or may_invite
                else []
            ),
        }
        return Response(TeamAccessScreenSerializer(data).data)
