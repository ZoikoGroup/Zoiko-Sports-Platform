"""Screen endpoint of the Organizer's Venues & Readiness page: GET /api/v1/organizer/venues/.

One permission-scoped read fills the whole page (summary, readiness queue, needs
attention, today's activity, regional snapshot), so its totals and lists always
agree. Everything comes from readiness.selectors.board; this file only shapes it.

Filters (P12.13, conventions "Screen filters"): `competition` and `region` narrow the
summary, queue, attention and activity alike; `regions` follows `competition` only;
`status` (the page's tab) narrows the queue only, so the tab counts stay visible; the
queue holds at most `limit` rows (default 50, at most 200) and `venues_total` says how
many matched. Each queue row carries check counts; the checks themselves come from
GET /api/v1/venue-readiness/{id}/ when the details panel opens.
"""

from typing import Any
from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from competitions.selectors import REGION_CHOICES
from platform_core.authorization import RequirePermission
from platform_core.filtering import parse_query_params
from platform_core.openapi import error_responses
from platform_core.workspace import HasWorkspaceContext, require_workspace_context
from readiness import selectors as readiness

VIEW_PERMISSION = "readiness.view"
DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class VenuesFilters(serializers.Serializer):
    competition = serializers.UUIDField(required=False, help_text="One of the organizer's competitions.")
    region = serializers.ChoiceField(choices=REGION_CHOICES, required=False, help_text="The event's region.")
    status = serializers.ChoiceField(
        choices=list(readiness.STATUSES), required=False, help_text="Queue rows with this status (the tab)."
    )
    limit = serializers.IntegerField(
        min_value=1,
        max_value=MAX_LIMIT,
        default=DEFAULT_LIMIT,
        help_text=f"The most queue rows to return (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}).",
    )


class SummarySerializer(serializers.Serializer):
    total = serializers.IntegerField(help_text="Venue readiness records in the queue (one per venue and event).")
    ready = serializers.IntegerField()
    pending_review = serializers.IntegerField()
    needs_attention = serializers.IntegerField()


class CheckCountSerializer(serializers.Serializer):
    complete = serializers.IntegerField()
    total = serializers.IntegerField()


class VenueSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The readiness record (one venue for one event).")
    venue_id = serializers.UUIDField()
    venue = serializers.CharField()
    event_id = serializers.UUIDField()
    event = serializers.CharField()
    competition_id = serializers.UUIDField()
    competition = serializers.CharField()
    city = serializers.CharField()
    country = serializers.CharField(help_text="ISO 3166-1 alpha-2.")
    region = serializers.CharField()
    time_zone = serializers.CharField(help_text="The event's IANA time zone.")
    starts_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=list(readiness.STATUSES))
    evidence_items = serializers.IntegerField(help_text="Evidence the venue submitted for its shared checks.")
    checks = CheckCountSerializer(allow_null=True, help_text="Null when the venue shares no checks.")
    issue = serializers.CharField(allow_null=True, help_text="Why it needs attention.")


class AttentionSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The check that needs attention.")
    readiness_id = serializers.UUIDField()
    venue = serializers.CharField()
    detail = serializers.CharField()
    severity = serializers.ChoiceField(choices=["high", "medium"])


class ActivitySerializer(serializers.Serializer):
    id = serializers.CharField()
    readiness_id = serializers.UUIDField()
    venue = serializers.CharField()
    summary = serializers.CharField()
    kind = serializers.ChoiceField(choices=["completed", "in_progress", "scheduled"])
    at = serializers.DateTimeField()
    time_zone = serializers.CharField()


class RegionSerializer(serializers.Serializer):
    region = serializers.CharField()
    ready = serializers.IntegerField()
    total = serializers.IntegerField()


class CompetitionOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class VenuesScreenSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    summary = SummarySerializer(help_text="Follows `competition` and `region`, not `status`.")
    venues = VenueSerializer(many=True, help_text="Soonest event first; at most `limit` rows.")
    venues_total = serializers.IntegerField(help_text="Queue rows matching the filters, before `limit`.")
    attention = AttentionSerializer(many=True)
    activity = ActivitySerializer(many=True, help_text="Today, in each event's time zone; newest first.")
    regions = RegionSerializer(many=True, help_text="Follows `competition` only, so regions can be compared.")
    competitions = CompetitionOptionSerializer(
        many=True, help_text="Every competition in the queue, by name: the Competition filter's options."
    )


def _venue(row: readiness.ReadinessRow) -> dict[str, Any]:
    record = row.record
    event = record.event
    competition = event.competition
    return {
        "id": record.public_id,
        "venue_id": record.venue.public_id,
        "venue": record.venue.name,
        "event_id": event.public_id,
        "event": event.name,
        "competition_id": competition.public_id,
        "competition": competition.name,
        "city": event.city,
        "country": event.country,
        "region": event.region,
        "time_zone": event.time_zone,
        "starts_at": event.starts_at,
        "status": row.status,
        "evidence_items": row.evidence_items,
        "checks": {"complete": row.complete, "total": len(row.checks)} if row.checks else None,
        "issue": row.issue,
    }


def screen(board: readiness.Board, *, status: str | None = None, limit: int = DEFAULT_LIMIT) -> dict[str, Any]:
    queue = [row for row in board.rows if status is None or row.status == status]
    return {
        "generated_at": board.generated_at,
        "summary": {
            "total": len(board.rows),
            "ready": board.count(readiness.READY),
            "pending_review": board.count(readiness.PENDING_REVIEW),
            "needs_attention": board.count(readiness.NEEDS_ATTENTION),
        },
        "venues": [_venue(row) for row in queue[:limit]],
        "venues_total": len(queue),
        "attention": [vars(item) for item in board.attention],
        "activity": [vars(item) for item in board.activity],
        "regions": [vars(item) for item in board.regions],
        "competitions": [vars(item) for item in board.competitions],
    }


class VenuesScreenView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(VIEW_PERMISSION)]

    @extend_schema(
        tags=["organizer"],
        summary="Venues & Readiness page",
        description=(
            "Readiness of the venues hosting the acting organizer's events: summary, queue, items needing "
            "attention, today's activity and totals by region, from one scoped read. Only checks the venue "
            "shared are included. `competition` and `region` narrow the summary, queue, attention and "
            "activity alike (`regions` follows `competition` only); `status` narrows the queue only; the "
            "queue holds at most `limit` rows and `venues_total` counts every match. A queue row has check "
            "counts; GET /api/v1/venue-readiness/{id}/ has the checks. Unknown parameters answer 400. Needs "
            "an organization workspace whose role grants `readiness.view`."
        ),
        parameters=[VenuesFilters],
        responses={200: VenuesScreenSerializer, **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        filters = parse_query_params(request, VenuesFilters)
        competition: UUID | None = filters.get("competition")
        board = readiness.board(context, competition=competition, region=filters.get("region"))
        data = screen(board, status=filters.get("status"), limit=filters["limit"])
        return Response(VenuesScreenSerializer(data).data)
