"""HTTP endpoints of the readiness module (resource endpoints; the page's read is in workspaces)."""

from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from access.selectors import can
from platform_core.authorization import RequirePermission, deny
from platform_core.idempotency import idempotent
from platform_core.openapi import IDEMPOTENCY_KEY_PARAMETER, error_responses
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

from .. import policies, selectors, services
from .serializers import (
    CheckReviewInputSerializer,
    CheckReviewSerializer,
    ReadinessDetailSerializer,
    UpdateRequestInputSerializer,
    UpdateRequestSerializer,
    detail,
)


class ReadinessDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(policies.VIEW)]

    @extend_schema(
        tags=["readiness"],
        summary="One venue's readiness for one event, with its checks",
        description=(
            "The details panel of the Venues & Readiness page: the queue row's fields plus every check the "
            "venue shared, in checklist order (the queue itself carries only counts). Needs an organization "
            "workspace whose role grants `readiness.view`; another organizer's readiness, or a cancelled "
            "event's, answers 404."
        ),
        responses={200: ReadinessDetailSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, readiness_id: UUID) -> Response:
        context = require_workspace_context(request)
        row = selectors.readiness_detail(context, readiness_id)
        if row is None:
            deny(visible=False)
        return Response(ReadinessDetailSerializer(detail(row)).data)


class UpdateRequestCreateView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(policies.REQUEST_UPDATE)]

    @extend_schema(
        tags=["readiness"],
        summary="Ask a venue to update its readiness",
        description=(
            "The event's organizer asks the venue to update its readiness for that event. The venue sees "
            "it in its activity feed. Needs an organization workspace whose role grants "
            "`readiness.request_update`; readiness of another organizer's event answers 404."
        ),
        request=UpdateRequestInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: UpdateRequestSerializer, **error_responses(400, 401, 403, 404, 409, 422)},
    )
    @idempotent("readiness.request_update")
    def post(self, request: Request, readiness_id: UUID) -> Response:
        context = require_workspace_context(request)
        readiness = selectors.readiness_record(context, readiness_id)
        if readiness is None:
            deny(visible=False)
        if not can(context, policies.REQUEST_UPDATE, readiness):
            deny(visible=True)
        serializer = UpdateRequestInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        update = services.request_update(
            readiness, message=serializer.validated_data["message"], actor=request.user, context=context
        )
        return Response(UpdateRequestSerializer(update).data, status=status.HTTP_201_CREATED)


class CheckReviewView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(policies.REVIEW)]

    @extend_schema(
        tags=["readiness"],
        summary="Accept a venue's readiness check, or send it back",
        description=(
            "The event's organizer reviews evidence the venue submitted for a shared check: "
            '`{"accepted": true}` accepts it; `{"accepted": false, "note": "…"}` sends it back with a reason '
            "(1 to 300 characters). Only a submitted check can be reviewed (409 `check_not_submitted`). A private "
            "check or another organizer's check answers 404. Needs `readiness.review`. The venue sees the "
            "outcome in its activity feed."
        ),
        request=CheckReviewInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: CheckReviewSerializer, **error_responses(400, 401, 403, 404, 409, 422)},
    )
    @idempotent("readiness.review")
    def post(self, request: Request, check_id: UUID) -> Response:
        context = require_workspace_context(request)
        check = selectors.shared_check(context, check_id)
        if check is None:
            deny(visible=False)
        if not can(context, policies.REVIEW, check.readiness):
            deny(visible=True)
        serializer = CheckReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reviewed = services.review_check(
            check,
            accepted=serializer.validated_data["accepted"],
            note=serializer.validated_data["note"],
            actor=request.user,
        )
        return Response(CheckReviewSerializer(reviewed).data)
