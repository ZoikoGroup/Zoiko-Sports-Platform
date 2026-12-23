"""HTTP endpoints of the organizations module.

- Invitation preview and acceptance (the emailed link, P2).
- Team & Access (P12.16; delegation rules of P12.3, D-058): members of the acting
  organization invite people, withdraw and resend invitations, change roles and end
  access; privileged grants, members' own requests and ownership transfers wait as access
  requests for someone else's decision. The organization always comes from the verified
  workspace context, never from the request.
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

from accounts.selectors import SessionSerializer, recently_confirmed, session_payload
from accounts.services import activate_context
from platform_core.authorization import InOrganization, Public, RequirePermission, deny
from platform_core.errors import ApiError
from platform_core.idempotency import idempotent
from platform_core.openapi import IDEMPOTENCY_KEY_PARAMETER, error_responses
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

from .. import selectors, services
from ..models import AccessRequest, Invitation, Organization
from .serializers import (
    AccessRequestInputSerializer,
    AccessRequestSerializer,
    DecisionInputSerializer,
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


def _request(access_request: AccessRequest, request: Request) -> dict[str, Any]:
    entry = selectors.request_entry(access_request, request.user)
    return dict(
        AccessRequestSerializer({**vars(entry), "roles": [{"code": c, "name": n} for c, n in entry.roles]}).data
    )


AWAITING_APPROVAL = (
    "Giving a privileged role (access admin, schedule reviewer, readiness reviewer, venue lead, event lead) as an "
    "owner needs the password re-entered within 5 minutes (POST /api/v1/me/step-up/; 403 `step_up_required` "
    "otherwise) and answers 202 with an access request: nothing changes until a second owner approves it, or "
    "Zoiko when there is none (D-058, D-062)."
)


class InvitationCreateView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("invitation.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Invite someone to your organization",
        description=(
            "Emails a single-use invitation (valid 72 hours, D-058) to join the acting organization with one or "
            "more roles (`role`, or `roles` primary first). An owner gives every offered role but ownership; an "
            "access administrator only viewer, competition manager, venue contributor, team coordinator and event "
            "participant (400 otherwise). An active member's address answers 409 `already_member`. A newer "
            "invitation to the same address replaces the earlier one. `message` is quoted in the email. "
            + AWAITING_APPROVAL
            + " Needs `invitation.manage`. Audited; publishes `invitation.created` (or `access_request.created`). "
            "Send a new Idempotency-Key per submission."
        ),
        request=InviteInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={
            201: TeamEntrySerializer,
            202: AccessRequestSerializer,
            **error_responses(400, 401, 403, 409),
        },
    )
    @idempotent("invitation.create")
    def post(self, request: Request) -> Response:
        organization = _organization(request)
        serializer = InviteInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.invite_member(
            organization=organization,
            actor=request.user,
            stepped_up=recently_confirmed(request),
            **serializer.validated_data,
        )
        if isinstance(result, AccessRequest):
            return Response(_request(result, request), status=status.HTTP_202_ACCEPTED)
        return Response(_entry(selectors.invitation_entry(result)), status=status.HTTP_201_CREATED)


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
            "should hold, primary first (`roles`, D-058). Refused: your own membership (403 `own_access`); for "
            "an access administrator, a member holding a role it can't give (403 `protected_member`) and such a "
            "role (400); ownership, which moves only by a transfer (400); dropping the last owner (409 "
            "`last_owner`). `version` must be the member's current version (409 `version_conflict` otherwise). "
            + AWAITING_APPROVAL
            + " Applies from the member's next request. Needs `membership.manage`. Audited; publishes "
            "`membership.role_changed` (or `access_request.created`)."
        ),
        request=MemberRoleInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={
            200: TeamEntrySerializer,
            202: AccessRequestSerializer,
            **error_responses(400, 401, 403, 404, 409),
        },
    )
    @idempotent("membership.change_role")
    def patch(self, request: Request, membership_id: UUID) -> Response:
        organization = _organization(request)
        serializer = MemberRoleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.change_member_role(
            organization=organization,
            membership_id=membership_id,
            actor=request.user,
            stepped_up=recently_confirmed(request),
            **serializer.validated_data,
        )
        if isinstance(result, AccessRequest):
            return Response(_request(result, request), status=status.HTTP_202_ACCEPTED)
        return Response(_entry(selectors.member_entry(result, request.user)))


class MembershipRemoveView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("membership.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="End a member's access",
        description=(
            "The member loses the organization's workspace on their next request; the record is kept "
            "(status revoked) and a new invitation can bring them back. Same refusals and `version` rule as "
            "changing a role; the last owner can't be removed (409 `last_owner`). Needs `membership.manage`. "
            "Audited; publishes `membership.status_changed`."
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


class InvitationResendView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("invitation.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Send an invitation again",
        description=(
            "Emails a new link with the same roles and a full 72 hours; the earlier link stops working at once "
            "(D-058). Works for a pending invitation of the acting organization, expired or not; anything else "
            "answers 404. An access administrator can't resend an invitation with a role it can't give (403 "
            "`protected_member`). Needs `invitation.manage`. Audited; publishes `invitation.revoked` and "
            "`invitation.created`."
        ),
        request=None,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: TeamEntrySerializer, **error_responses(400, 401, 403, 404)},
    )
    @idempotent("invitation.resend")
    def post(self, request: Request, invitation_id: UUID) -> Response:
        invitation = services.resend_invitation(
            organization=_organization(request), invitation_id=invitation_id, actor=request.user
        )
        return Response(_entry(selectors.invitation_entry(invitation)), status=status.HTTP_201_CREATED)


class OwnershipTransferView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission("membership.manage")]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Transfer ownership to a member",
        description=(
            "An owner nominates an active member to own the organization in their place (D-058). Needs the "
            "password re-entered within 5 minutes (403 `step_up_required`). Answers an access request awaiting "
            "the nominee: they accept, then a second owner (or Zoiko, when there is none) approves, and "
            "ownership moves at once; the nominating owner keeps their other roles. Only an owner may start it "
            "(403); yourself or a member who already owns it are refused. Needs `membership.manage`. Audited; "
            "publishes `access_request.created`."
        ),
        request=None,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: AccessRequestSerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("membership.transfer_ownership")
    def post(self, request: Request, membership_id: UUID) -> Response:
        access_request = services.start_ownership_transfer(
            organization=_organization(request),
            membership_id=membership_id,
            actor=request.user,
            stepped_up=recently_confirmed(request),
        )
        return Response(_request(access_request, request), status=status.HTTP_201_CREATED)


REQUEST_ERRORS = (
    "404 for a request of another organization; 409 `request_closed` or `request_expired` once it is no longer open."
)


class AccessRequestCreateView(APIView):
    permission_classes = [IsAuthenticated, InOrganization]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Ask for a role",
        description=(
            "A member asks for one or more roles in the organization they act in; roles they hold are left out "
            "and ownership can't be asked for (400). An owner, or an access administrator for the roles it may "
            "give, decides; a privileged role an owner approves then waits for a second owner (D-058). One open "
            "request per member (409 `request_pending`); undecided requests lapse after 72 hours. Any role of an "
            "organization workspace. Audited; publishes `access_request.created`."
        ),
        request=AccessRequestInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: AccessRequestSerializer, **error_responses(400, 401, 403, 409)},
    )
    @idempotent("access_request.create")
    def post(self, request: Request) -> Response:
        serializer = AccessRequestInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access_request = services.request_access(
            organization=_organization(request), actor=request.user, **serializer.validated_data
        )
        return Response(_request(access_request, request), status=status.HTTP_201_CREATED)


class AccessRequestApproveView(APIView):
    permission_classes = [IsAuthenticated, InOrganization]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Approve an access request",
        description=(
            "Approves and applies it at once. Privileged grants and ownership transfers need a second owner, "
            "never the one who asked or the member concerned, with the password re-entered within 5 minutes "
            "(403 `step_up_required`); a member's own request needs an owner, or an access administrator for "
            "the roles it may give (403 `not_approver` otherwise). An ownership transfer waits for the nominee "
            "first (409 `nominee_pending`). If the member changed since it was requested, it is canceled instead "
            "(answer `status` canceled, the reason in `decision_note`). "
            + REQUEST_ERRORS
            + " Audited; publishes `access_request.decided` and the change's "
            "own events."
        ),
        request=DecisionInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: AccessRequestSerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("access_request.approve")
    def post(self, request: Request, request_id: UUID) -> Response:
        serializer = DecisionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access_request = services.approve_request(
            organization=_organization(request),
            request_id=request_id,
            actor=request.user,
            stepped_up=recently_confirmed(request),
            **serializer.validated_data,
        )
        return Response(_request(access_request, request))


class AccessRequestDeclineView(APIView):
    permission_classes = [IsAuthenticated, InOrganization]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Decline an access request",
        description=(
            "Anyone who may approve it declines it; the nominee may decline an ownership transfer (403 "
            "`not_approver` otherwise). Nothing changes. " + REQUEST_ERRORS + " Audited; publishes "
            "`access_request.decided`."
        ),
        request=DecisionInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: AccessRequestSerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("access_request.decline")
    def post(self, request: Request, request_id: UUID) -> Response:
        serializer = DecisionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access_request = services.decline_request(
            organization=_organization(request), request_id=request_id, actor=request.user, **serializer.validated_data
        )
        return Response(_request(access_request, request))


class AccessRequestCancelView(APIView):
    permission_classes = [IsAuthenticated, InOrganization]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Withdraw your access request",
        description=(
            "The person who made a request withdraws it (403 for anyone else). " + REQUEST_ERRORS + " Audited; "
            "publishes `access_request.decided`."
        ),
        request=None,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: AccessRequestSerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("access_request.cancel")
    def post(self, request: Request, request_id: UUID) -> Response:
        access_request = services.cancel_request(
            organization=_organization(request), request_id=request_id, actor=request.user
        )
        return Response(_request(access_request, request))


class AccessRequestAcceptView(APIView):
    permission_classes = [IsAuthenticated, InOrganization]

    @extend_schema(
        tags=TEAM_TAGS,
        summary="Accept ownership",
        description=(
            "The nominee of an ownership transfer accepts it (403 for anyone else); it then waits for a second "
            "owner's approval. " + REQUEST_ERRORS + " Audited; publishes `access_request.decided` (status "
            "pending)."
        ),
        request=None,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: AccessRequestSerializer, **error_responses(400, 401, 403, 404, 409)},
    )
    @idempotent("access_request.accept")
    def post(self, request: Request, request_id: UUID) -> Response:
        access_request = services.accept_ownership(
            organization=_organization(request), request_id=request_id, actor=request.user
        )
        return Response(_request(access_request, request))
