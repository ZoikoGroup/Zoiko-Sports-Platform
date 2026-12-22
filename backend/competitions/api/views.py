"""HTTP endpoints of the competitions module (resource endpoints, P5.6).

The organization a competition belongs to always comes from the verified workspace
context, never from the request body.
"""

from collections.abc import Callable, Sequence
from typing import Any
from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from organizations.selectors import acting_organization, active_venues, organization_by_public_id
from platform_core.authorization import RequirePermission, deny
from platform_core.errors import ApiError
from platform_core.filtering import parse_query_params
from platform_core.idempotency import idempotent
from platform_core.openapi import IDEMPOTENCY_KEY_PARAMETER, error_responses
from platform_core.pagination import CursorPage
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

from .. import policies, selectors, services
from .serializers import (
    CancelImpactSerializer,
    CompetitionCancelInputSerializer,
    CompetitionFilters,
    CompetitionInputSerializer,
    CompetitionSerializer,
    EventAbandonInputSerializer,
    EventCancelInputSerializer,
    EventCorrectionInputSerializer,
    EventFilters,
    EventInputSerializer,
    EventSerializer,
    EventTimeInputSerializer,
    NameFilters,
    TeamFilters,
    TeamInputSerializer,
    TeamSerializer,
    VenueFilters,
    VenueOptionSerializer,
    VenueRecordInputSerializer,
    VenueRecordSerializer,
    VersionInputSerializer,
)

CanView = RequirePermission(policies.VIEW)
CanCreate = RequirePermission(policies.CREATE)
CanCreateEvent = RequirePermission(policies.CREATE_EVENT)
CanManageStatus = RequirePermission(policies.MANAGE_STATUS)


def _field_error(field: str, message: str) -> ApiError:
    return ApiError("validation_error", message, fields={field: [message]})


def _acting_organizer(request: Request) -> Any:
    """The acting organization (from the workspace, never the body); 403 without one."""
    organization = acting_organization(require_workspace_context(request))
    if organization is None:
        deny(visible=True)
    return organization


class CompetitionListCreateView(APIView):
    # Listing needs competition.view; creating needs competition.create (see get_permissions).
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    def get_permissions(self) -> Sequence[Any]:
        if self.request.method == "POST":
            return [IsAuthenticated(), HasWorkspaceContext(), CanCreate()]
        return super().get_permissions()

    @extend_schema(
        tags=["competitions"],
        summary="Your organization's competitions",
        description=(
            "The competitions the acting organization owns, newest first, in cursor pages, each with its "
            "event count and first and last event start. Filters: `q` (name), `sport`, `status`, `region` "
            "(has an event there). Needs an organization workspace whose role grants `competition.view`; "
            "other organizations' competitions are never included."
        ),
        parameters=[CompetitionFilters],
        responses={200: CompetitionSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        filters = parse_query_params(request, CompetitionFilters)
        paginator = self.pagination_class(ordering=("-created_at", "-id"))
        page = paginator.paginate_queryset(selectors.visible_competitions(context, **filters), request, view=self)
        return paginator.get_paginated_response(CompetitionSerializer(page, many=True).data)

    @extend_schema(
        tags=["competitions"],
        summary="Create a competition",
        description=(
            "Creates a Draft competition owned by the acting organizer organization (taken from the workspace, "
            "never the body): name, sport key, country and IANA time zone are required; subdivision, season "
            "label, description and local start and end dates are optional (D-055). Needs `competition.create`. "
            "Audited; publishes `competition.created`. Send a new Idempotency-Key per submission: a retry with "
            "the same key returns the same competition."
        ),
        request=CompetitionInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: CompetitionSerializer, **error_responses(400, 401, 403, 409, 422)},
    )
    @idempotent("competition.create")
    def post(self, request: Request) -> Response:
        context = require_workspace_context(request)
        organization = acting_organization(context)
        if organization is None:
            deny(visible=True)
        serializer = CompetitionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        competition = services.create_competition(
            organization=organization, actor=request.user, **serializer.validated_data
        )
        # Read back through the selector so the response has the same shape as the list.
        created = selectors.visible_competition(context, competition.public_id)
        return Response(CompetitionSerializer(created).data, status=status.HTTP_201_CREATED)


class CompetitionDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]

    @extend_schema(
        tags=["competitions"],
        summary="One of your organization's competitions",
        description=(
            "One competition of the acting organization, with its event count and first and last event "
            "start. Needs `competition.view`; another organization's competition answers 404."
        ),
        responses={200: CompetitionSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, competition_id: UUID) -> Response:
        competition = selectors.visible_competition(require_workspace_context(request), competition_id)
        if competition is None:
            deny(visible=False)
        return Response(CompetitionSerializer(competition).data)


class CompetitionEventListCreateView(APIView):
    # Listing needs competition.view; scheduling needs event.create (see get_permissions).
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    def get_permissions(self) -> Sequence[Any]:
        if self.request.method == "POST":
            return [IsAuthenticated(), HasWorkspaceContext(), CanCreateEvent()]
        return super().get_permissions()

    @extend_schema(
        tags=["competitions"],
        summary="A competition's events",
        description=(
            "The events of one of the acting organization's competitions, soonest first, in cursor pages. "
            "Needs `competition.view`; another organization's competition answers 404."
        ),
        responses={200: EventSerializer(many=True), **error_responses(400, 401, 403, 404)},
    )
    def get(self, request: Request, competition_id: UUID) -> Response:
        context = require_workspace_context(request)
        competition = selectors.visible_competition(context, competition_id)
        if competition is None:
            deny(visible=False)
        paginator = self.pagination_class(ordering=("starts_at", "id"))
        page = paginator.paginate_queryset(selectors.competition_events(competition), request, view=self)
        return paginator.get_paginated_response(EventSerializer(page, many=True).data)

    @extend_schema(
        tags=["competitions"],
        summary="Schedule an event",
        description=(
            "Schedules an event of one of the acting organization's competitions at a venue organization "
            "(`venue_id`) or at one of its venue records (`venue_record_id`). Needs `event.create`; another "
            "organization's competition answers 404; a completed, canceled or archived competition answers 409 "
            "competition_closed. The country is an ISO 3166-1 code of the reference data and sets the event's "
            "region. The start is an instant with its UTC offset, plus the event's IANA time zone; when the "
            "competition has dates, its local day must fall within them. Audited; publishes `event.scheduled`. "
            "Send a new Idempotency-Key per submission."
        ),
        request=EventInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: EventSerializer, **error_responses(400, 401, 403, 404, 409, 422)},
    )
    @idempotent("event.create")
    def post(self, request: Request, competition_id: UUID) -> Response:
        context = require_workspace_context(request)
        competition = selectors.visible_competition(context, competition_id)
        if competition is None:
            deny(visible=False)
        serializer = EventInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        venue = venue_record = None
        if data.get("venue_id"):
            venue = organization_by_public_id(data["venue_id"])
            if venue is None:
                raise _field_error("venue_id", "Choose an active venue organization.")
        else:
            venue_record = selectors.visible_venue_record(context, data["venue_record_id"])
            if venue_record is None:
                raise _field_error("venue_record_id", "Choose one of your organization's venue records.")
        event = services.schedule_event(
            competition=competition,
            name=data["name"],
            venue=venue,
            venue_record=venue_record,
            city=data["city"],
            country=data["country"],
            time_zone=data["time_zone"],
            starts_at=data["starts_at"],
            actor=request.user,
        )
        return Response(EventSerializer(event).data, status=status.HTTP_201_CREATED)


class EventListView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    @extend_schema(
        tags=["competitions"],
        summary="Your organization's events by local date",
        description=(
            "The events of all the acting organization's competitions whose start, in the event's own time "
            "zone, falls between `from` and `to` (both included, at most 92 days), soonest first, in cursor "
            "pages. Optional filters: `competition`, `region`, `status`. Needs `competition.view`."
        ),
        parameters=[EventFilters],
        responses={200: EventSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, EventFilters)
        events = selectors.organizer_events(
            require_workspace_context(request),
            date_from=filters["from"],
            date_to=filters["to"],
            competition_id=filters.get("competition"),
            region=filters.get("region", ""),
            status=filters.get("status", ""),
        )
        paginator = self.pagination_class(ordering=("starts_at", "id"))
        page = paginator.paginate_queryset(events, request, view=self)
        return paginator.get_paginated_response(EventSerializer(page, many=True).data)


class VenueOptionsView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanCreateEvent]
    pagination_class = CursorPage

    @extend_schema(
        tags=["competitions"],
        summary="Venues an event can be scheduled at",
        description=(
            "Active venue organizations, by name, in cursor pages; `q` searches the name. These are the "
            "`venue_id` choices for scheduling an event. Needs `event.create`. Until company decision C01, "
            "any active venue organization may host (D-047)."
        ),
        parameters=[VenueFilters],
        responses={200: VenueOptionSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, VenueFilters)
        paginator = self.pagination_class(ordering=("name", "id"))
        page = paginator.paginate_queryset(active_venues(filters.get("q", "")), request, view=self)
        return paginator.get_paginated_response(VenueOptionSerializer(page, many=True).data)


class VenueRecordListCreateView(APIView):
    # Listing needs competition.view; adding a record needs event.create (it is for hosting events).
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    def get_permissions(self) -> Sequence[Any]:
        if self.request.method == "POST":
            return [IsAuthenticated(), HasWorkspaceContext(), CanCreateEvent()]
        return super().get_permissions()

    @extend_schema(
        tags=["competitions"],
        summary="Your organization's venue records",
        description=(
            "Venues the acting organization keeps a record of because they are not on the platform yet "
            "(D-055 1.4), by name, in cursor pages; `q` searches the name. They are the `venue_record_id` "
            "choices for scheduling an event. Needs `competition.view`."
        ),
        parameters=[NameFilters],
        responses={200: VenueRecordSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, NameFilters)
        records = selectors.venue_records(require_workspace_context(request), q=filters.get("q", ""))
        paginator = self.pagination_class(ordering=("name", "id"))
        page = paginator.paginate_queryset(records, request, view=self)
        return paginator.get_paginated_response(VenueRecordSerializer(page, many=True).data)

    @extend_schema(
        tags=["competitions"],
        summary="Add a venue record",
        description=(
            "Records a venue that is not on the platform yet, owned by the acting organizer organization: "
            "name, city, country, optional subdivision and IANA time zone. It has no account or access; it "
            "can be linked to its verified organization later, by consent (D-058). Duplicate names are "
            "allowed. Needs `event.create`; audited. Send a new Idempotency-Key per submission."
        ),
        request=VenueRecordInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: VenueRecordSerializer, **error_responses(400, 401, 403, 409, 422)},
    )
    @idempotent("venue_record.create")
    def post(self, request: Request) -> Response:
        organization = _acting_organizer(request)
        serializer = VenueRecordInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = services.create_venue_record(
            organization=organization, actor=request.user, **serializer.validated_data
        )
        return Response(VenueRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class TeamListCreateView(APIView):
    # Listing needs competition.view; adding a team needs competition.create.
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    def get_permissions(self) -> Sequence[Any]:
        if self.request.method == "POST":
            return [IsAuthenticated(), HasWorkspaceContext(), CanCreate()]
        return super().get_permissions()

    @extend_schema(
        tags=["competitions"],
        summary="Your organization's reference teams",
        description=(
            "Teams the acting organizer keeps a record of (D-062: organizer-scoped reference teams), by "
            "name, in cursor pages; filters `q` (name) and `sport`. Needs `competition.view`."
        ),
        parameters=[TeamFilters],
        responses={200: TeamSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, TeamFilters)
        held = selectors.teams(
            require_workspace_context(request), q=filters.get("q", ""), sport=filters.get("sport", "")
        )
        paginator = self.pagination_class(ordering=("name", "id"))
        page = paginator.paginate_queryset(held, request, view=self)
        return paginator.get_paginated_response(TeamSerializer(page, many=True).data)

    @extend_schema(
        tags=["competitions"],
        summary="Add a reference team",
        description=(
            "Records a team that is not on the platform yet (name and sport key), held by the acting "
            "organizer organization. It has no account or access; it can be linked to its verified club "
            "later, by consent (D-058). Needs `competition.create`; audited. Send a new Idempotency-Key per "
            "submission."
        ),
        request=TeamInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: TeamSerializer, **error_responses(400, 401, 403, 409, 422)},
    )
    @idempotent("team.create")
    def post(self, request: Request) -> Response:
        organization = _acting_organizer(request)
        serializer = TeamInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        team = services.create_team(organization=organization, actor=request.user, **serializer.validated_data)
        return Response(TeamSerializer(team).data, status=status.HTTP_201_CREATED)


# --- Lifecycle commands (P5.3) ---------------------------------------------------------
#
# One endpoint per status move. Each takes the record's `version` (409 version_conflict when it
# moved on), needs an Idempotency-Key, and answers with the record as it is now. A move its status
# doesn't allow answers 409 transition_not_allowed (with `allowed_actions`); an allowed move whose
# guards fail answers 409 transition_blocked (with `reasons`).

COMMAND_ERRORS = error_responses(400, 401, 403, 404, 409, 422)


def _competition_command(
    action: str,
    *,
    body: type[Any],
    summary: str,
    description: str,
    run: Callable[[Any, Any, dict[str, Any]], Any],
) -> type[APIView]:
    """A POST endpoint for one competition status move, behind competition.manage_status."""

    class CompetitionCommandView(APIView):
        permission_classes = [IsAuthenticated, HasWorkspaceContext, CanManageStatus]

        @extend_schema(
            tags=["competitions"],
            summary=summary,
            description=description,
            request=body,
            parameters=[IDEMPOTENCY_KEY_PARAMETER],
            responses={200: CompetitionSerializer, **COMMAND_ERRORS},
        )
        @idempotent(f"competition.{action}")
        def post(self, request: Request, competition_id: UUID) -> Response:
            context = require_workspace_context(request)
            competition = selectors.visible_competition(context, competition_id)
            if competition is None:
                deny(visible=False)
            serializer = body(data=request.data)
            serializer.is_valid(raise_exception=True)
            run(competition, request.user, dict(serializer.validated_data))
            return Response(CompetitionSerializer(selectors.visible_competition(context, competition_id)).data)

    name = "Competition" + action.title().replace("_", "") + "View"
    CompetitionCommandView.__name__ = CompetitionCommandView.__qualname__ = name
    return CompetitionCommandView


def _event_command(
    action: str,
    *,
    permission: str,
    body: type[Any],
    summary: str,
    description: str,
    run: Callable[[Any, Any, dict[str, Any]], Any],
) -> type[APIView]:
    """A POST endpoint for one event status move or correction."""

    class EventCommandView(APIView):
        permission_classes = [IsAuthenticated, HasWorkspaceContext, RequirePermission(permission)]

        @extend_schema(
            tags=["competitions"],
            summary=summary,
            description=description,
            request=body,
            parameters=[IDEMPOTENCY_KEY_PARAMETER],
            responses={200: EventSerializer, **COMMAND_ERRORS},
        )
        @idempotent(f"event.{action}")
        def post(self, request: Request, event_id: UUID) -> Response:
            context = require_workspace_context(request)
            event = selectors.visible_event(context, event_id)
            if event is None:
                deny(visible=False)
            serializer = body(data=request.data)
            serializer.is_valid(raise_exception=True)
            run(event, request.user, dict(serializer.validated_data))
            return Response(EventSerializer(selectors.visible_event(context, event_id)).data)

    name = "Event" + action.title().replace("_", "") + "View"
    EventCommandView.__name__ = EventCommandView.__qualname__ = name
    return EventCommandView


_NEEDS_STATUS = "Needs `competition.manage_status`; another organization's competition answers 404."
_NEEDS_EVENT_STATUS = "Needs `event.manage_status`; another organization's event answers 404."
_NEEDS_RUN = (
    "Needs `event.run` (the event lead's permission until the D-062 roles; the assigned-lead check comes "
    "with the duty roster, P12.2); another organization's event answers 404."
)

CompetitionActivateView = _competition_command(
    "activate",
    body=VersionInputSerializer,
    summary="Activate a competition",
    description=(
        "Draft → Active (D-055 1.2). Refused with 409 transition_blocked, listing every reason, unless the "
        "sport is enabled (the pilot sports), the country is a live market, both dates are set and every "
        "event that is not canceled falls within them. " + _NEEDS_STATUS + " Audited; publishes "
        "`competition.activated`."
    ),
    run=lambda competition, user, data: services.activate_competition(
        competition=competition, version=data["version"], actor=user
    ),
)

CompetitionCompleteView = _competition_command(
    "complete",
    body=VersionInputSerializer,
    summary="Complete a competition",
    description=(
        "Active → Completed. Refused with 409 transition_blocked while any event is not completed, "
        "abandoned or canceled. " + _NEEDS_STATUS + " Audited; publishes `competition.completed`."
    ),
    run=lambda competition, user, data: services.complete_competition(
        competition=competition, version=data["version"], actor=user
    ),
)

CompetitionCancelView = _competition_command(
    "cancel",
    body=CompetitionCancelInputSerializer,
    summary="Cancel a competition",
    description=(
        "Draft or Active → Canceled, with a reason. Read GET .../cancel-preview/ first and send its "
        "`open_events`: the events that have not started are canceled with it, each on its own record "
        "(audited, `event.canceled` with cause competition_canceled); if that number changed, 409 "
        "impact_changed. Refused with 409 transition_blocked while an event is in progress. "
        + _NEEDS_STATUS
        + " Audited; publishes `competition.canceled`."
    ),
    run=lambda competition, user, data: services.cancel_competition(
        competition=competition,
        version=data["version"],
        reason=data["reason"],
        open_events=data["open_events"],
        actor=user,
    ),
)

CompetitionArchiveView = _competition_command(
    "archive",
    body=VersionInputSerializer,
    summary="Archive a competition",
    description=(
        "Completed or Canceled → Archived; `archived_from` keeps the outcome and nothing is deleted "
        "(D-055 1.2). " + _NEEDS_STATUS + " Audited; publishes `competition.archived`."
    ),
    run=lambda competition, user, data: services.archive_competition(
        competition=competition, version=data["version"], actor=user
    ),
)


class CompetitionCancelPreviewView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanManageStatus]

    @extend_schema(
        tags=["competitions"],
        summary="What canceling a competition would affect",
        description=(
            "The impact preview (Doc 01 §03): the events that have not started (canceled with the "
            "competition), the events in progress (which block it) and how many have finished. Changes "
            "nothing. " + _NEEDS_STATUS
        ),
        responses={200: CancelImpactSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, competition_id: UUID) -> Response:
        competition = selectors.visible_competition(require_workspace_context(request), competition_id)
        if competition is None:
            deny(visible=False)
        return Response(CancelImpactSerializer(selectors.cancel_impact(competition)).data)


EventScheduleView = _event_command(
    "schedule",
    permission=policies.MANAGE_EVENT_STATUS,
    body=VersionInputSerializer,
    summary="Schedule a Draft event",
    description=(
        "Draft → Scheduled; not under a completed, canceled or archived competition (409 "
        "competition_closed), and its local day must fall within the competition's dates. "
        + _NEEDS_EVENT_STATUS
        + " Audited; publishes `event.scheduled`."
    ),
    run=lambda event, user, data: services.schedule_draft_event(event=event, version=data["version"], actor=user),
)

EventCancelView = _event_command(
    "cancel",
    permission=policies.MANAGE_EVENT_STATUS,
    body=EventCancelInputSerializer,
    summary="Cancel an event before it starts",
    description=(
        "Draft or Scheduled → Canceled, with a reason and the time it takes effect (now by default, never in "
        "the future); a canceled event never gets an end time (D-057). An event that started is abandoned "
        "instead. " + _NEEDS_EVENT_STATUS + " Audited; publishes `event.canceled`."
    ),
    run=lambda event, user, data: services.cancel_event(
        event=event,
        version=data["version"],
        reason=data["reason"],
        effective_at=data.get("effective_at"),
        actor=user,
    ),
)

EventStartView = _event_command(
    "start",
    permission=policies.RUN_EVENT,
    body=EventTimeInputSerializer,
    summary="Record an event's actual start",
    description=(
        "Scheduled → In progress (D-057): the actual start (now by default, never in the future) and the zone "
        "it was entered in. Only in an Active competition (409 transition_blocked otherwise). "
        + _NEEDS_RUN
        + " Audited; publishes `event.started`."
    ),
    run=lambda event, user, data: services.start_event(
        event=event, version=data["version"], at=data.get("at"), time_zone=data.get("time_zone", ""), actor=user
    ),
)

EventCompleteView = _event_command(
    "complete",
    permission=policies.RUN_EVENT,
    body=EventTimeInputSerializer,
    summary="Record an event's actual end",
    description=(
        "In progress → Completed (D-057): the actual end, on or after the start and never in the future. "
        + _NEEDS_RUN
        + " Audited; publishes `event.completed`."
    ),
    run=lambda event, user, data: services.complete_event(
        event=event, version=data["version"], at=data.get("at"), time_zone=data.get("time_zone", ""), actor=user
    ),
)

EventAbandonView = _event_command(
    "abandon",
    permission=policies.RUN_EVENT,
    body=EventAbandonInputSerializer,
    summary="Abandon an event that started",
    description=(
        "In progress → Abandoned (started, then stopped; D-057): the actual end and a reason. "
        + _NEEDS_RUN
        + " Audited; publishes `event.abandoned`."
    ),
    run=lambda event, user, data: services.abandon_event(
        event=event,
        version=data["version"],
        reason=data["reason"],
        at=data.get("at"),
        time_zone=data.get("time_zone", ""),
        actor=user,
    ),
)

EventCorrectTimesView = _event_command(
    "correct_times",
    permission=policies.RUN_EVENT,
    body=EventCorrectionInputSerializer,
    summary="Correct an event's actual times",
    description=(
        "A second, independent event lead corrects the actual start and/or end of an event that started "
        "(D-057), with a reason; the person who recorded a time can't correct it (409 "
        "independent_lead_required). The status doesn't change; the previous times stay in the audit trail. "
        + _NEEDS_RUN
        + " Publishes `event.times_corrected`."
    ),
    run=lambda event, user, data: services.correct_event_times(
        event=event,
        version=data["version"],
        reason=data["reason"],
        actual_start_at=data.get("actual_start_at"),
        actual_end_at=data.get("actual_end_at"),
        time_zone=data.get("time_zone", ""),
        actor=user,
    ),
)
