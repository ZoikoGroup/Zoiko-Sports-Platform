"""Reading venue readiness (the readiness module's public read interface).

Every read starts from access.selectors.scope_to_context: an organizer sees the
readiness of venues hosting its own events, and nothing else (P3.3). Only checks
the venue shared are ever read for the organizer: unshared checks don't count
towards totals, statuses or evidence, and are never listed.

Readiness status of one venue for one event (D-047), from its shared checks:
- needs_attention: a check has changes requested, or is open past its due time;
- ready: it has checks and every one is accepted;
- pending_review: anything else (planning, evidence submitted, in review).
Severity of an attention item: high for a critical check, else medium.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol, cast
from uuid import UUID

from django.db.models import Count, Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from access.selectors import scope_to_context
from competitions.selectors import upcoming_events, visible_event
from platform_core.timeutils import to_local
from platform_core.workspace import WorkspaceContext

from .models import CheckState, ReadinessCheck, ReadinessEvidence, UpdateRequest, VenueReadiness

READY = "ready"
PENDING_REVIEW = "pending_review"
NEEDS_ATTENTION = "needs_attention"
STATUSES = (READY, PENDING_REVIEW, NEEDS_ATTENTION)
# A check as the pages show it: accepted; open or submitted; changes requested or overdue.
CHECK_VIEW_STATES = ("complete", "pending", "attention")
ACTIVITY_LIMIT = 8
# What the page reads of a check and of a record: loading less keeps 500 venues fast (P12.13).
CHECK_FIELDS = (
    "public_id",
    "readiness_id",
    "title",
    "state",
    "critical",
    "note",
    "due_at",
    "submitted_at",
    "reviewed_at",
)
RECORD_FIELDS = (
    "public_id",
    "venue__public_id",
    "venue__name",
    "event__public_id",
    "event__name",
    "event__city",
    "event__country",
    "event__region",
    "event__time_zone",
    "event__starts_at",
    "event__competition__public_id",
    "event__competition__name",
)


class SharedCheck(Protocol):
    """The fields of a shared check the page reads (a plain row, not a model: P12.13)."""

    public_id: UUID
    readiness_id: int
    title: str
    state: str
    critical: bool
    note: str
    due_at: datetime | None
    submitted_at: datetime | None
    reviewed_at: datetime | None
    evidence_count: int


@dataclass(frozen=True)
class CheckView:
    id: UUID
    title: str
    # complete (accepted), pending (open or submitted), attention (changes requested or overdue)
    state: str
    label: str
    critical: bool
    evidence: int
    detail: str = ""


@dataclass(frozen=True)
class ReadinessRow:
    record: VenueReadiness
    status: str
    # Every shared check in order; in board() rows, only the checks needing attention (P12.13).
    checks: list[CheckView]
    evidence_items: int
    complete: int
    issue: str | None
    # How many shared checks the record has (also when `checks` holds only the problems).
    total: int


@dataclass(frozen=True)
class AttentionItem:
    id: UUID
    readiness_id: UUID
    venue: str
    detail: str
    severity: str


@dataclass(frozen=True)
class ActivityItem:
    id: str
    readiness_id: UUID
    venue: str
    summary: str
    kind: str
    at: datetime
    time_zone: str


@dataclass(frozen=True)
class RegionTotal:
    region: str
    ready: int
    total: int


@dataclass(frozen=True)
class CompetitionChoice:
    id: UUID
    name: str


@dataclass
class Board:
    """The page's data for one Competition and Region choice (P12.13, conventions "Screen filters").

    rows, attention and activity follow both filters; regions follows the competition only
    (comparing regions is its point); competitions lists every competition in the queue, for
    the Competition filter's options.
    """

    generated_at: datetime
    rows: list[ReadinessRow] = field(default_factory=list)
    attention: list[AttentionItem] = field(default_factory=list)
    activity: list[ActivityItem] = field(default_factory=list)
    regions: list[RegionTotal] = field(default_factory=list)
    competitions: list[CompetitionChoice] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for row in self.rows if row.status == status)


def visible_readiness(context: WorkspaceContext | None) -> QuerySet[VenueReadiness]:
    """Readiness of venues hosting the context's own events (not cancelled), soonest event first."""
    queryset = (
        VenueReadiness.objects.select_related("event__competition__organization", "venue")
        .exclude(event__status="canceled")
        .order_by("event__starts_at", "pk")
    )
    return scope_to_context(queryset, context, owner_field="event__competition__organization_id")


def readiness_record(context: WorkspaceContext | None, public_id: UUID) -> VenueReadiness | None:
    """One visible readiness record, or None (unknown and not visible look the same: 404)."""
    return visible_readiness(context).filter(public_id=public_id).first()


def shared_check(context: WorkspaceContext | None, public_id: UUID) -> ReadinessCheck | None:
    """One shared check of visible readiness, or None: a private check looks unknown (404)."""
    return (
        ReadinessCheck.objects.select_related("readiness__event__competition__organization", "readiness__venue")
        .filter(public_id=public_id, shared=True, readiness__in=visible_readiness(context))
        .first()
    )


def setup_candidates(context: WorkspaceContext | None, *, now: datetime | None = None) -> QuerySet:
    """The context's upcoming events whose venue has no checklist yet (P12.12), soonest first.

    Only events at a venue organization: a venue record (not on the platform yet, P5.2) has nobody to
    work through a checklist until it is linked to its organization.
    """
    events = upcoming_events(context, now=now or timezone.now()).filter(venue__isnull=False)
    has_checklist = VenueReadiness.objects.filter(event=OuterRef("pk"), venue=OuterRef("venue"))
    return events.exclude(Exists(has_checklist))


def setup_event(context: WorkspaceContext | None, public_id: UUID):
    """One of the context's events to set a checklist up for, or None (404)."""
    return visible_event(context, public_id)


def check_titles(public_ids: list[str]) -> dict[str, str]:
    """Check titles by public UUID (as strings); unknown IDs are left out (consumers' lookups)."""
    valid = []
    for value in public_ids:
        try:
            valid.append(UUID(str(value)))
        except ValueError:
            continue
    rows = ReadinessCheck.objects.filter(public_id__in=valid).values_list("public_id", "title")
    return {str(public_id): title for public_id, title in rows}


def readiness_labels(public_ids: list[str]) -> dict[str, tuple[str, str]]:
    """(event name, venue name) by readiness public UUID (as strings); unknown IDs are left out (consumers)."""
    valid = []
    for value in public_ids:
        try:
            valid.append(UUID(str(value)))
        except ValueError:
            continue
    rows = VenueReadiness.objects.filter(public_id__in=valid).values_list("public_id", "event__name", "venue__name")
    return {str(public_id): (event, venue) for public_id, event, venue in rows}


@dataclass(frozen=True)
class OverdueCheck:
    """An open check past its due time, with both sides named (system read for P12.14)."""

    check_id: UUID
    readiness_id: UUID
    event_id: UUID
    venue_id: UUID
    organizer_id: UUID
    due_at: datetime
    shared: bool
    critical: bool


def overdue_checks(*, now: datetime, since: datetime) -> list[OverdueCheck]:
    """Checks still open whose due time fell in [since, now), earliest first (no workspace: a job's read).

    Private checks are included (the venue owns them); the `shared` flag lets a consumer
    acting for the organizer leave them out. Checks of canceled events are never overdue.
    """
    rows: Any = (
        ReadinessCheck.objects.filter(state=CheckState.OPEN, due_at__gte=since, due_at__lt=now)
        .exclude(readiness__event__status="canceled")
        .order_by("due_at", "public_id")
        .values_list(
            "public_id",
            "readiness__public_id",
            "readiness__event__public_id",
            "readiness__venue__public_id",
            "readiness__event__competition__organization__public_id",
            "due_at",
            "shared",
            "critical",
        )
    )
    return [OverdueCheck(*row) for row in rows]


def _is_overdue(check: SharedCheck, now: datetime) -> bool:
    return check.state == CheckState.OPEN and check.due_at is not None and check.due_at < now


def _view(check: SharedCheck, now: datetime) -> CheckView:
    evidence = check.evidence_count
    if check.state == CheckState.ACCEPTED:
        return CheckView(check.public_id, check.title, "complete", "Accepted", check.critical, evidence)
    if check.state == CheckState.CHANGES_REQUESTED:
        detail = f"{check.title}: changes requested" + (f" ({check.note})" if check.note else "")
        return CheckView(
            check.public_id, check.title, "attention", "Changes requested", check.critical, evidence, detail
        )
    if _is_overdue(check, now):
        return CheckView(
            check.public_id, check.title, "attention", "Overdue", check.critical, evidence, f"{check.title} is overdue"
        )
    label = "Submitted" if check.state == CheckState.SUBMITTED else "Open"
    return CheckView(check.public_id, check.title, "pending", label, check.critical, evidence)


def _status(checks: list[CheckView]) -> str:
    if any(c.state == "attention" for c in checks):
        return NEEDS_ATTENTION
    if checks and all(c.state == "complete" for c in checks):
        return READY
    return PENDING_REVIEW


def _local_day(now: datetime, time_zone: str) -> tuple[datetime, datetime]:
    """Today in `time_zone`, as [start, end): computed once per zone, then compared as instants (P12.13)."""
    start = to_local(now, time_zone).replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
    # Wall-clock arithmetic: the next local midnight, also across a daylight-saving change.
    return start, start + timedelta(days=1)


def _activity(record: VenueReadiness, check: SharedCheck, today: tuple[datetime, datetime]) -> list[ActivityItem]:
    """What happened to (or is due for) a shared check today (`today`: the event's local day)."""
    zone = record.event.time_zone
    venue = record.venue.name
    start, end = today
    items = []

    def item(kind: str, summary: str, at: datetime) -> ActivityItem:
        return ActivityItem(f"{check.public_id}:{kind}", record.public_id, venue, summary, kind, at, zone)

    reviewed, submitted, due = check.reviewed_at, check.submitted_at, check.due_at
    if reviewed is not None and start <= reviewed < end:
        if check.state == CheckState.ACCEPTED:
            items.append(item("completed", f"Readiness check completed: {check.title}", reviewed))
        else:
            items.append(item("in_progress", f"Changes requested: {check.title}", reviewed))
    elif check.state == CheckState.SUBMITTED and submitted is not None and start <= submitted < end:
        items.append(item("in_progress", f"Evidence submitted for review: {check.title}", submitted))
    if check.state != CheckState.ACCEPTED and due is not None and start <= due < end:
        items.append(item("scheduled", f"Due today: {check.title}", due))
    return items


def _shared_checks(records: list[VenueReadiness], *, private_too: bool = False) -> dict[int, list[SharedCheck]]:
    """The shared checks of these records, in checklist order, with their evidence counted (one query).

    Read as plain rows of only the fields the page uses: at 500 venues that is 7,000 checks (P12.13).
    `private_too` is for the venue's own reads only (P12.11): every check, with its `shared` flag.
    """
    checks_by_record: dict[int, list[SharedCheck]] = defaultdict(list)
    if not records:
        return checks_by_record
    checks = ReadinessCheck.objects.filter(readiness__in=records)
    if not private_too:
        checks = checks.filter(shared=True)
    fields = (*CHECK_FIELDS, "shared") if private_too else CHECK_FIELDS
    rows = (
        checks.annotate(evidence_count=Count("evidence"))
        .order_by("readiness_id", "position")
        .values_list(*fields, "evidence_count", named=True)
    )
    for row in rows:
        checks_by_record[row.readiness_id].append(row)
    return checks_by_record


def _row(record: VenueReadiness, checks: list[SharedCheck], now: datetime) -> ReadinessRow:
    views = [_view(check, now) for check in checks]
    # Critical problems first, then checklist order.
    problems = sorted((v for v in views if v.state == "attention"), key=lambda v: not v.critical)
    return ReadinessRow(
        record=record,
        status=_status(views),
        checks=views,
        evidence_items=sum(v.evidence for v in views),
        complete=sum(1 for v in views if v.state == "complete"),
        issue=problems[0].detail if problems else None,
        total=len(views),
    )


@dataclass
class _BoardFacts:
    counts: dict[int, tuple[int, int]]  # readiness pk -> (shared checks, accepted)
    evidence: dict[int, int]  # readiness pk -> evidence items of shared checks
    problems: dict[int, list[SharedCheck]]  # changes requested or overdue, checklist order
    recent: dict[int, list[SharedCheck]]  # reviewed, submitted or due inside `window`


def _board_facts(records: list[VenueReadiness], now: datetime, *, window: tuple[datetime, datetime]) -> _BoardFacts:
    """What the queue needs from the shared checks, counted by the database (P12.13).

    At 500 records that is 7,000 checks: reading them all as rows cost most of the page's time,
    so only the few that need attention, or have something today, come back as rows.
    """
    shared = ReadinessCheck.objects.filter(readiness__in=records, shared=True)
    counts = {
        row["readiness_id"]: (row["total"], row["accepted"])
        for row in shared.order_by()
        .values("readiness_id")
        .annotate(total=Count("pk"), accepted=Count("pk", filter=Q(state=CheckState.ACCEPTED)))
    }
    evidence = dict(
        ReadinessEvidence.objects.filter(check_item__readiness__in=records, check_item__shared=True)
        .order_by()
        .values("check_item__readiness_id")
        .annotate(items=Count("pk"))
        .values_list("check_item__readiness_id", "items")
    )
    overdue = Q(state=CheckState.OPEN, due_at__isnull=False, due_at__lt=now)
    start, end = window
    today = (
        Q(reviewed_at__gte=start, reviewed_at__lt=end)
        | Q(submitted_at__gte=start, submitted_at__lt=end)
        | Q(due_at__gte=start, due_at__lt=end)
    )

    def rows(condition: Q) -> dict[int, list[SharedCheck]]:
        found: dict[int, list[SharedCheck]] = defaultdict(list)
        for row in (
            shared.filter(condition)
            .annotate(evidence_count=Count("evidence"))
            .order_by("readiness_id", "position")
            .values_list(*CHECK_FIELDS, "evidence_count", named=True)
        ):
            found[row.readiness_id].append(row)
        return found

    return _BoardFacts(counts, evidence, rows(Q(state=CheckState.CHANGES_REQUESTED) | overdue), rows(today))


def readiness_detail(
    context: WorkspaceContext | None, public_id: UUID, *, now: datetime | None = None
) -> ReadinessRow | None:
    """One visible record with its shared checks (the details panel, P12.13), or None (404)."""
    record = readiness_record(context, public_id)
    if record is None:
        return None
    return _row(record, _shared_checks([record])[record.pk], now or timezone.now())


def board(
    context: WorkspaceContext | None,
    *,
    competition: UUID | None = None,
    region: str | None = None,
    now: datetime | None = None,
) -> Board:
    """Everything the Venues & Readiness page shows for one Competition and Region choice.

    Five queries whatever the number of records (P12.13): the scoped records, then from their
    shared checks the counts per record, the evidence per record, the checks that need attention
    and the checks with something today. Queue rows carry counts; their `checks` hold only the
    checks needing attention (the details panel reads every check).
    """
    now = now or timezone.now()
    result = Board(generated_at=now)
    scoped = visible_readiness(context).select_related(None).select_related("event__competition", "venue")
    records = list(scoped.only(*RECORD_FIELDS))
    choices = {r.event.competition.public_id: r.event.competition.name for r in records}
    result.competitions = [
        CompetitionChoice(id_, name) for id_, name in sorted(choices.items(), key=lambda item: (item[1], str(item[0])))
    ]
    in_competition = [r for r in records if competition is None or r.event.competition.public_id == competition]
    if not in_competition:
        return result
    # Each time zone's "today", computed once; the activity read covers the widest window.
    days = {zone: _local_day(now, zone) for zone in {r.event.time_zone for r in in_competition}}
    facts = _board_facts(
        in_competition, now, window=(min(d[0] for d in days.values()), max(d[1] for d in days.values()))
    )

    regions: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for record in in_competition:
        problems = [_view(check, now) for check in facts.problems.get(record.pk, [])]
        total, accepted = facts.counts.get(record.pk, (0, 0))
        status = NEEDS_ATTENTION if problems else READY if total and accepted == total else PENDING_REVIEW
        first = sorted(problems, key=lambda v: not v.critical)  # critical first, then checklist order
        row = ReadinessRow(
            record=record,
            status=status,
            checks=problems,
            evidence_items=facts.evidence.get(record.pk, 0),
            complete=accepted,
            issue=first[0].detail if first else None,
            total=total,
        )
        totals = regions[record.event.region]
        totals[0] += row.status == READY
        totals[1] += 1
        if region is not None and record.event.region != region:
            continue
        result.rows.append(row)
        for problem in problems:
            result.attention.append(
                AttentionItem(
                    problem.id,
                    record.public_id,
                    record.venue.name,
                    problem.detail,
                    "high" if problem.critical else "medium",
                )
            )
        for check in facts.recent.get(record.pk, []):
            result.activity.extend(_activity(record, check, days[record.event.time_zone]))

    result.attention.sort(key=lambda a: (a.severity != "high", a.venue))
    result.activity.sort(key=lambda a: a.at, reverse=True)
    result.activity = result.activity[:ACTIVITY_LIMIT]
    result.regions = [
        RegionTotal(region, ready, total)
        for region, (ready, total) in sorted(regions.items(), key=lambda item: (-item[1][1], item[0]))
    ]
    return result


# --- The venue's own readiness (P12.11, D-050) -----------------------------------
#
# A venue reads its own records: every check, shared or private (the organizer reads
# shared ones only, above), and the update requests organizers sent, message included.

VENUE_EVENTS_LIMIT = 200
VENUE_REQUESTS_LIMIT = 10


class VenueCheckRow(SharedCheck, Protocol):
    shared: bool


@dataclass(frozen=True)
class VenueCheck:
    view: CheckView
    shared: bool
    note: str
    due_at: datetime | None
    submitted_at: datetime | None


@dataclass(frozen=True)
class VenueRequest:
    id: UUID
    readiness_id: UUID
    event: str
    organizer: str
    message: str
    created_at: datetime


@dataclass
class VenueBoard:
    """The venue's Readiness page: one row per event it hosts, and the latest update requests."""

    generated_at: datetime
    rows: list[ReadinessRow] = field(default_factory=list)
    requests: list[VenueRequest] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for row in self.rows if row.status == status)


@dataclass(frozen=True)
class VenueDetail:
    row: ReadinessRow
    checks: list[VenueCheck]
    requests: list[VenueRequest]


def own_readiness(context: WorkspaceContext | None) -> QuerySet[VenueReadiness]:
    """The readiness of events the context's venue hosts (not cancelled), soonest event first."""
    queryset = (
        VenueReadiness.objects.select_related("event__competition__organization", "venue")
        .exclude(event__status="canceled")
        .order_by("event__starts_at", "pk")
    )
    return scope_to_context(queryset, context, owner_field="venue_id")


def own_check(context: WorkspaceContext | None, public_id: UUID) -> ReadinessCheck | None:
    """One of the venue's own checks (shared or private), or None (404)."""
    return (
        ReadinessCheck.objects.select_related("readiness__event__competition__organization", "readiness__venue")
        .filter(public_id=public_id, readiness__in=own_readiness(context))
        .first()
    )


def _requests(records: list[VenueReadiness], limit: int | None = None) -> list[VenueRequest]:
    requests = (
        UpdateRequest.objects.filter(readiness__in=records)
        .select_related("readiness__event", "requested_by_organization")
        .order_by("-created_at", "-pk")
    )
    if limit is not None:
        requests = requests[:limit]
    return [
        VenueRequest(
            r.public_id,
            r.readiness.public_id,
            r.readiness.event.name,
            r.requested_by_organization.name,
            r.message,
            r.created_at,
        )
        for r in requests
    ]


def venue_board(context: WorkspaceContext | None, *, now: datetime | None = None) -> VenueBoard:
    """Everything the venue's Readiness page shows: three queries whatever the number of events."""
    now = now or timezone.now()
    result = VenueBoard(generated_at=now)
    records = list(own_readiness(context).select_related(None).select_related("event__competition", "venue"))
    if not records:
        return result
    checks = _shared_checks(records, private_too=True)
    result.rows = [_row(record, checks[record.pk], now) for record in records]
    result.requests = _requests(records, VENUE_REQUESTS_LIMIT)
    return result


def venue_detail(
    context: WorkspaceContext | None, public_id: UUID, *, now: datetime | None = None
) -> VenueDetail | None:
    """One of the venue's records with every check and every update request, or None (404)."""
    record = own_readiness(context).filter(public_id=public_id).first()
    if record is None:
        return None
    now = now or timezone.now()
    rows = cast(list[VenueCheckRow], _shared_checks([record], private_too=True)[record.pk])
    row = _row(record, list(rows), now)
    checks = [
        VenueCheck(view, check.shared, check.note, check.due_at, check.submitted_at)
        for view, check in zip(row.checks, rows, strict=True)
    ]
    return VenueDetail(row, checks, _requests([record]))
