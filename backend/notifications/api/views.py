"""HTTP endpoints of the notifications module: the person's inbox and the bell's counts.

Every inbox endpoint needs a signed-in person acting in a workspace ("context" rule); each
reads only that person's notifications in that workspace (notifications.selectors). The
preferences endpoint needs only a signed-in person: choices are theirs in every workspace.
"""

import hashlib
from uuid import UUID

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from platform_core.authorization import deny
from platform_core.filtering import parse_query_params
from platform_core.idempotency import idempotent
from platform_core.openapi import IDEMPOTENCY_KEY_PARAMETER, error_responses
from platform_core.pagination import CursorPage
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

from .. import selectors, services
from ..models import Recipient
from .serializers import (
    AcknowledgeInputSerializer,
    BadgesSerializer,
    NotificationFilters,
    NotificationSerializer,
    PreferencesInputSerializer,
    PreferencesSerializer,
    ReadAllInputSerializer,
    ReadAllSerializer,
    ReceiptSerializer,
    notification_data,
)

TAGS = ["notifications"]
SCOPE = (
    "Only your own notifications in the workspace you are acting in, while your role there still grants "
    "what the notification is about; anything else answers 404."
)


def _own(request: Request, notification_id: UUID) -> Recipient:
    recipient = selectors.notification(request.user, require_workspace_context(request), notification_id)
    if recipient is None:
        deny(visible=False)
    return recipient


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]
    pagination_class = CursorPage

    @extend_schema(
        tags=TAGS,
        summary="Your notifications",
        description=(
            "Newest first, cursor-paginated. `view`: all (default), unread, or acknowledgment (waiting for your "
            "confirmation). Opening this list never marks anything read. " + SCOPE
        ),
        parameters=[NotificationFilters],
        responses={200: NotificationSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        filters = parse_query_params(request, NotificationFilters)
        rows = selectors.inbox(request.user, context, view=filters["view"])
        paginator = self.pagination_class(ordering=("-created_at", "-id"))
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response([notification_data(r) for r in page])


class NotificationDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=TAGS,
        summary="One notification",
        description="Reading it does not mark it read: the client marks it read when the person opens it. " + SCOPE,
        responses={200: NotificationSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, notification_id: UUID) -> Response:
        return Response(NotificationSerializer(notification_data(_own(request, notification_id))).data)


class NotificationReadView(APIView):
    """POST …/read/ and …/unread/ (the `read` flag of the route)."""

    permission_classes = [IsAuthenticated, HasWorkspaceContext]
    read = True

    @extend_schema(
        tags=TAGS,
        summary="Mark a notification read (or unread)",
        description="Sets or clears the read time; repeating it changes nothing. " + SCOPE,
        request=None,
        responses={200: NotificationSerializer, **error_responses(401, 403, 404)},
    )
    def post(self, request: Request, notification_id: UUID) -> Response:
        recipient = services.mark_read(_own(request, notification_id), read=self.read)
        return Response(NotificationSerializer(notification_data(recipient)).data)


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=TAGS,
        summary="Mark all your notifications read",
        description=(
            "Marks read every unread notification of this workspace created up to `as_of` (the server time of the "
            "read the person saw), so one that arrives meanwhile stays unread. " + SCOPE
        ),
        request=ReadAllInputSerializer,
        responses={200: ReadAllSerializer, **error_responses(400, 401, 403)},
    )
    def post(self, request: Request) -> Response:
        serializer = ReadAllInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        as_of = serializer.validated_data.get("as_of") or timezone.now()
        inbox = selectors.inbox(request.user, require_workspace_context(request))
        updated = services.mark_all_read(inbox, as_of=as_of)
        return Response(ReadAllSerializer({"updated": updated, "as_of": as_of}).data)


class NotificationAcknowledgeView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=TAGS,
        summary="Acknowledge a notification",
        description=(
            "Confirms you received the notification's exact `revision` and returns the receipt; confirming again "
            "returns the same receipt. 409: `acknowledgment_not_required`, `revision_mismatch` (it changed: read "
            "it again), `notice_superseded` (a newer one replaced it), `acknowledgment_closed` (revoked or "
            "waived). Acknowledging records a receipt only: it never changes the request or record it is about. "
            "Audited (`notification.acknowledged`). " + SCOPE
        ),
        request=AcknowledgeInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={200: ReceiptSerializer, **error_responses(400, 401, 403, 404, 409, 422)},
    )
    @idempotent("notification.acknowledge")
    def post(self, request: Request, notification_id: UUID) -> Response:
        context = require_workspace_context(request)
        recipient = _own(request, notification_id)
        serializer = AcknowledgeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        acknowledgment = services.acknowledge(
            recipient, revision=serializer.validated_data["revision"], actor=request.user, context=context
        )
        return Response(
            ReceiptSerializer(
                {
                    "receipt_id": acknowledgment.public_id,
                    "notification_id": recipient.public_id,
                    "revision": acknowledgment.revision,
                    "acknowledged_at": acknowledgment.acknowledged_at,
                    "role": acknowledgment.role,
                    "policy_version": acknowledgment.policy_version,
                }
            ).data
        )


class BadgesView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=TAGS,
        summary="The bell's counts",
        description=(
            "Unread active notifications and those waiting for your acknowledgment, in the workspace you are "
            "acting in (zero in the Individual workspace). Poll it (the page does every 60 seconds while "
            "visible); send the last `ETag` in `If-None-Match` and an unchanged count answers 304 with no body."
        ),
        parameters=[OpenApiParameter("If-None-Match", str, OpenApiParameter.HEADER, required=False)],
        responses={
            200: BadgesSerializer,
            304: OpenApiResponse(description="The counts have not changed."),
            **error_responses(401, 403),
        },
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        counts = selectors.badges(request.user, context)
        tag = hashlib.sha256(f"{context.id}:{counts['unread']}:{counts['needs_acknowledgment']}".encode()).hexdigest()
        etag = f'W/"{tag[:32]}"'
        if request.headers.get("If-None-Match") == etag:
            response = Response(status=304)
        else:
            response = Response(BadgesSerializer({"notifications": counts, "as_of": timezone.now()}).data)
        response["ETag"] = etag
        response["Cache-Control"] = "private, no-cache"
        return response


def _preferences(request: Request) -> Response:
    data = {
        "email_available": settings.NOTIFICATIONS_EMAIL_ENABLED,
        "categories": selectors.preference_settings(request.user),
    }
    return Response(PreferencesSerializer(data).data)


class NotificationPreferencesView(APIView):
    """GET and PUT /api/v1/me/notification-preferences/: the person's own choices (P7.5 part 2)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=TAGS,
        summary="Your notification preferences",
        description=(
            "Every category with your choice per channel (in-app, email). Locked channels are required "
            "(operational and security notices, D-059) or not offered. Your own choices, in every workspace."
        ),
        responses={200: PreferencesSerializer, **error_responses(401)},
    )
    def get(self, request: Request) -> Response:
        return _preferences(request)

    @extend_schema(
        tags=TAGS,
        summary="Change your notification preferences",
        description=(
            "Sets the listed choices and answers with all of them. A change affects only notifications built "
            "after it. 400 `validation_error` when a channel is locked. Repeating it changes nothing. Audited "
            "(`notification.preferences_changed`) when something changed."
        ),
        request=PreferencesInputSerializer,
        responses={200: PreferencesSerializer, **error_responses(400, 401)},
    )
    def put(self, request: Request) -> Response:
        serializer = PreferencesInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_preferences(request.user, serializer.validated_data["preferences"])
        return _preferences(request)
