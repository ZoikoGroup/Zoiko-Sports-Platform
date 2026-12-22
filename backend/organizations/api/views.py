"""HTTP endpoints of the organizations module.

- Invitation preview and acceptance (the emailed link, P2).
- Team & Access (P12.16, D-053): members of the acting organization invite people,
  withdraw invitations, change roles and end access. The organization always comes
  from the verified workspace context, never from the request.
"""

from typing import Any
from uuid import UUID

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.selectors import SessionSerializer, session_payload
from accounts.services import activate_context
from platform_core.authorization import Public, RequirePermission, deny
from platform_core.errors import ApiError
from platform_core.idempotency import idempotent
from platform_core.openapi import IDEMPOTENCY_KEY_PARAMETER, error_responses
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

from .. import selectors, services
from ..models import Invitation, Organization
from .serializers import (
    InvitationPreviewSerializer,
    InvitationTokenSerializer,
    InviteInputSerializer,
    MemberRemoveInputSerializer,
    MemberRoleInputSerializer,
    TeamEntrySerializer,
    mask_email,
)

TAGS = ["invitations"]
TEAM_TAGS = ["team"]


@method_decorator(csrf_protect, name="dispatch")
class InvitationView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitation"

    def token(self, request: Request) -> str:
        serializer = InvitationTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data["token"]


class InvitationPreviewView(InvitationView):
    """What an emailed invitation offers, so the person can decide before signing in.

    POST (not GET) keeps the token out of URLs and access logs.
    """

    permission_classes = [Public]

    @extend_schema(
        tags=TAGS,
        summary="Preview an invitation",
        request=InvitationTokenSerializer,
        responses={200: InvitationPreviewSerializer, **error_responses(400, 403, 429)},
    )
    def post(self, request: Request) -> Response:
        invitation = selectors.invitation_for_token(self.token(request))
        if (
            invitation is None
            or invitation.status == Invitation.Status.REVOKED
            or invitation.organization.status != Organization.Status.ACTIVE
        ):
            raise ApiError("invitation_invalid", services.INVALID_INVITATION)
        organization = invitation.organization
        return Response(
            {
                "organization": {"name": organization.name, "kind": organization.kind},
                "account_type": selectors.KIND_TO_ACCOUNT_TYPE[Organization.Kind(organization.kind)],
                "role": invitation.role_id,
                "role_name": invitation.role.name,
                "email": mask_email(invitation.email),
                "expires_at": invitation.expires_at,
                "state": services.invitation_state(invitation),
            }
        )


class InvitationAcceptView(InvitationView):
    """Join the organization and enter its workspace (the invitation's address must be the user's)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=TAGS,
        summary="Accept an invitation",
        description=(
            "Creates (or reactivates) the membership, marks the invitation used and makes the organization's "
            "workspace the active context. Errors: invitation_invalid, invitation_expired, invitation_used (409), "
            "invitation_email_mismatch (403), already_member (409)."
        ),
        request=InvitationTokenSerializer,
        responses={200: SessionSerializer, **error_responses(400, 401, 403, 409, 429)},
    )
    def post(self, request: Request) -> Response:
        membership = services.accept_invitation(token=self.token(request), user=request.user)
        context = selectors.find_context(request.user, str(membership.organization.public_id))
        if context is not None:
            activate_context(request, context)
        return Response(session_payload(request))


# --- Team & Access (P12.16, D-053) -------------------------------------------------


def _organization(request: Request) -> Organization:
    organization = selectors.acting_organization(require_workspace_context(request))
    if organization is None:
        deny(visible=True)
    return organization


def _entry(entry: selectors.TeamEntry) -> dict[str, Any]:
    return dict(TeamEntrySerializer(entry).data)


class InvitationCreateView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("invitation.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Invite someone to your organization",
        description=(
            "Emails a single-use invitation to join the acting organization with a role. The role must be "
            "offered for the organization's kind and must not manage access (those stay with Zoiko, D-053); "
            "an active member's address answers 409 `already_member`. A newer invitation to the same address "
            "replaces the earlier one. `message` is quoted in the email and not stored. Needs "
            "`invitation.manage`. Audited; publishes `invitation.created`. Send a new Idempotency-Key per "
            "submission."
        ),
        request=InviteInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: TeamEntrySerializer, **error_responses(400, 401, 403, 409)},
    )
    @idempotent("invitation.create")
    def post(self, request: Request) -> Response:
        organization = _organization(request)
        serializer = InviteInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = services.invite_member(organization=organization, actor=request.user, **serializer.validated_data)
        return Response(_entry(selectors.invitation_entry(invitation)), status=status.HTTP_201_CREATED)


class InvitationRevokeView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("invitation.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Withdraw an invitation",
        description=(
            "The link stops working at once. Only a pending invitation of the acting organization can be "
            "withdrawn; anything else answers 404. Needs `invitation.manage`. Audited; publishes "
            "`invitation.revoked`."
        ),
        request=None,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={204: None, **error_responses(400, 401, 403, 404)},
    )
    @idempotent("invitation.revoke")
    def post(self, request: Request, invitation_id: UUID) -> Response:
        services.withdraw_invitation(
            organization=_organization(request), invitation_id=invitation_id, actor=request.user
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MembershipDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("membership.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Change a member's role",
        description=(
            "Gives a member of the acting organization another role (`role`), or the exact set of roles they "
            "should hold, primary first (`roles`, D-058). Refused: your own membership (403 "
            "`own_access`), a member whose role manages access and a role that manages access (D-053: Zoiko "
            "only; 403 `protected_member` / 400). `version` must be the member's current version (409 "
            "`version_conflict` otherwise). Applies from the member's next request. Needs `membership.manage`. "
            "Audited; publishes `membership.role_changed`."
        ),
        request=MemberRoleInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: TeamEntrySerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("membership.change_role")
    def patch(self, request: Request, membership_id: UUID) -> Response:
        organization = _organization(request)
        serializer = MemberRoleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = services.change_member_role(
            organization=organization, membership_id=membership_id, actor=request.user, **serializer.validated_data
        )
        return Response(_entry(selectors.member_entry(membership, request.user)))


class MembershipRemoveView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("membership.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="End a member's access",
        description=(
            "The member loses the organization's workspace on their next request; the record is kept "
            "(status revoked) and a new invitation can bring them back. Same refusals and `version` rule as "
            "changing a role. Needs `membership.manage`. Audited; publishes `membership.status_changed`."
        ),
        request=MemberRemoveInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: TeamEntrySerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("membership.remove")
    def post(self, request: Request, membership_id: UUID) -> Response:
        organization = _organization(request)
        serializer = MemberRemoveInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = services.remove_member(
            organization=organization, membership_id=membership_id, actor=request.user, **serializer.validated_data
        )
        return Response(_entry(selectors.member_entry(membership, request.user)))
