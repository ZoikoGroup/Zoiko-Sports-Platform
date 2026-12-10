"""Screen endpoints of the Venue's Readiness page (P12.11, P12.5, D-050).

- GET /api/v1/venue/readiness/: the events the acting venue hosts, each with its status and
  check counts over every check (shared and private), and the latest update requests.
- GET /api/v1/venue/readiness/{id}/: one event's checklist, every check with what the venue
  needs to act on it (due time, the organizer's reason when changes were requested, whether
  it is private), and every update request about it, message included.

Built from readiness.selectors.venue_board and venue_detail; this file only shapes them.
Evidence is submitted through POST /api/v1/readiness-checks/{id}/evidence/.
"""

from typing import Any
from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from platform_core.authorization import RequirePermission, deny
from platform_core.openapi import error_responses
from platform_core.workspace import HasWorkspaceContext, require_workspace_context
from readiness import selectors as readiness

VIEW_PERMISSION = "readiness.venue_view"


class VenueSummarySerializer(serializers.Serializer):
    total = serializers.IntegerField(help_text="Events the venue hosts that have a checklist.")
    ready = serializers.IntegerField()
    pending_review = serializers.IntegerField()
    needs_attention = serializers.IntegerField()


class VenueCheckCountSerializer(serializers.Serializer):
    complete = serializers.IntegerField()
    total = serializers.IntegerField()


class VenueEventSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The readiness record (this venue for one event).")
    event_id = serializers.UUIDField()
    event = serializers.CharField()
    competition = serializers.CharField()
    organizer = serializers.CharField(help_text="The organization running the event.")
    city = serializers.CharField()
    time_zone = serializers.CharField(help_text="The event's IANA time zone.")
    starts_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=list(readiness.STATUSES))
    checks = VenueCheckCountSerializer(
        allow_null=True, help_text="Every check, shared and private; null without checks."
    )
    to_do = serializers.IntegerField(help_text="Checks waiting for the venue: open or changes requested.")
    issue = serializers.CharField(allow_null=True, help_text="Why it needs attention.")


class RequestSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    readiness_id = serializers.UUIDField()
    event = serializers.CharField()
    organizer = serializers.CharField()
    message = serializers.CharField()
    created_at = serializers.DateTimeField()


class VenueReadinessScreenSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    venue = serializers.CharField(help_text="The acting venue's name.")
    summary = VenueSummarySerializer()
    events = VenueEventSerializer(many=True, help_text=f"Soonest first; at most {readiness.VENUE_EVENTS_LIMIT}.")
    events_total = serializers.IntegerField()
    requests = RequestSerializer(many=True, help_text=f"Newest first; at most {readiness.VENUE_REQUESTS_LIMIT}.")


class VenueCheckSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    state = serializers.ChoiceField(choices=list(readiness.CHECK_VIEW_STATES))
    # A field named "label" shadows Field.label for the type checker only; DRF treats it as a field.
    label = serializers.CharField(help_text="Accepted, Submitted, Open, Changes requested or Overdue.")  # type: ignore[assignment]
    critical = serializers.BooleanField()
    shared = serializers.BooleanField(help_text="False: private to the venue; the organizer never sees it.")
    note = serializers.CharField(help_text="The organizer's reason when changes were requested, else empty.")
    due_at = serializers.DateTimeField(allow_null=True)
    submitted_at = serializers.DateTimeField(allow_null=True)
    evidence_items = serializers.IntegerField()
    can_submit = serializers.BooleanField(help_text="False once the organizer accepted it.")


class VenueReadinessDetailSerializer(VenueEventSerializer):
    check_list = VenueCheckSerializer(many=True, help_text="Every check, in checklist order.")
    requests = RequestSerializer(many=True, help_text="Every update request about this event, newest first.")


def _to_do(row: readiness.ReadinessRow) -> int:
    return sum(1 for check in row.checks if check.label in ("Open", "Overdue", "Changes requested"))


def _event(row: readiness.ReadinessRow) -> dict[str, Any]:
    record = row.record
    event = record.event
    return {
        "id": record.public_id,
        "event_id": event.public_id,
        "event": event.name,
        "competition": event.competition.name,
        "organizer": event.competition.organization.name,
        "city": event.city,
        "time_zone": event.time_zone,
        "starts_at": event.starts_at,
        "status": row.status,
        "checks": {"complete": row.complete, "total": len(row.checks)} if row.checks else None,
        "to_do": _to_do(row),
        "issue": row.issue,
    }


def screen(board: readiness.VenueBoard, venue: str) -> dict[str, Any]:
    return {
        "generated_at": board.generated_at,
        "venue": venue,
        "summary": {
            "total": len(board.rows),
            "ready": board.count(readiness.READY),
            "pending_review": board.count(readiness.PENDING_REVIEW),
            "needs_attention": board.count(readiness.NEEDS_ATTENTION),
        },
        "events": [_event(row) for row in board.rows[: readiness.VENUE_EVENTS_LIMIT]],
        "events_total": len(board.rows),
        "requests": [vars(request) for request in board.requests],
    }


def detail(found: readiness.VenueDetail) -> dict[str, Any]:
    return {
        **_event(found.row),
        "check_list": [
            {
                "id": check.view.id,
                "title": check.view.title,
                "state": check.view.state,
                "label": check.view.label,
                "critical": check.view.critical,
                "shared": check.shared,
                "note": check.note,
                "due_at": check.due_at,
                "submitted_at": check.submitted_at,
                "evidence_items": check.view.evidence,
                "can_submit": check.view.state != "complete",
            }
            for check in found.checks
        ],
        "requests": [vars(request) for request in found.requests],
    }


class VenueReadinessScreenView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(VIEW_PERMISSION)]

    @extend_schema(
        tags=["venue"],
        operation_id="venue_readiness_screen",
        summary="Venue: Readiness page",
        description=(
            "The events the acting venue hosts (not cancelled), each with its readiness status and check counts "
            "over every check, shared and private, plus the latest update requests from organizers, message "
            "included. Needs a venue workspace whose role grants `readiness.venue_view`."
        ),
        responses={200: VenueReadinessScreenSerializer, **error_responses(401, 403)},
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        board = readiness.venue_board(context)
        return Response(VenueReadinessScreenSerializer(screen(board, context.organization_name)).data)


class VenueReadinessDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(VIEW_PERMISSION)]

    @extend_schema(
        tags=["venue"],
        operation_id="venue_readiness_checklist",
        summary="Venue: one event's checklist",
        description=(
            "Every check of one event the acting venue hosts (shared and private), with due times, the "
            "organizer's reasons and evidence counts, and every update request about it. Another venue's "
            "readiness, or a cancelled event's, answers 404. Needs `readiness.venue_view`."
        ),
        responses={200: VenueReadinessDetailSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, readiness_id: UUID) -> Response:
        context = require_workspace_context(request)
        found = readiness.venue_detail(context, readiness_id)
        if found is None:
            deny(visible=False)
        return Response(VenueReadinessDetailSerializer(detail(found)).data)
