"""Tables of the competitions module (P5.2, on the company decisions D-055, D-057, D-058, D-062).

- Competition: one bounded competition of one organizer organization (`organization`), for one
  sport of the reference catalogue, based in one country (optionally one subdivision) with one IANA
  time zone, optional season label, description and local start and end dates. No edition level:
  a recurrence is a new competition (D-055).
- Event: one date of a competition at a venue, with its place (city, a reference country and the
  operating region derived from it), IANA time zone and scheduled start. The venue is a venue
  organization on the platform, or one of the organizer's venue records (not on the platform yet).
  The event lead's actual start and end are kept with who recorded them and how (D-057).
- VenueRecord and Team: records with no account, membership or inbox (D-055 1.4). An organizer keeps
  venue records and reference teams; a club organization holds its own teams (D-062). A record may
  later be linked to a verified organization, only by consent (LinkRequest, D-058).
- EventParticipation: an organization invited to take part in an event; accepted participation is
  the second access gate (P5.5).

Instants are UTC; dates are local calendar days in the competition's time zone. The allowed status
moves are data in competitions.lifecycle (P5.3); the services that write participation and links come
with P5.4/P5.5.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from platform_core.models import PlatformModel, VersionedModel

# Choice sets live at module level so each model's Meta can turn them into
# database CHECK constraints (D-046).


class CompetitionStatus(models.TextChoices):
    """D-055 1.2: Draft → Active / Canceled; Active → Completed / Canceled; Completed, Canceled → Archived."""

    DRAFT = "draft", "Draft"
    ACTIVE = "active", "Active"
    COMPLETED = "completed", "Completed"
    CANCELED = "canceled", "Canceled"
    ARCHIVED = "archived", "Archived"


class ArchivedOutcome(models.TextChoices):
    """The outcome an archived competition keeps (D-055 1.2)."""

    COMPLETED = "completed", "Completed"
    CANCELED = "canceled", "Canceled"


class EventStatus(models.TextChoices):
    """D-055 1.3: Draft → Scheduled / Canceled; Scheduled → In progress / Canceled; In progress →
    Completed / Abandoned. Abandoned = started and stopped; Canceled = never started."""

    DRAFT = "draft", "Draft"
    SCHEDULED = "scheduled", "Scheduled"
    IN_PROGRESS = "in_progress", "In progress"
    COMPLETED = "completed", "Completed"
    ABANDONED = "abandoned", "Abandoned"
    CANCELED = "canceled", "Canceled"


class TimeSource(models.TextChoices):
    """How an actual start or end was recorded (D-057)."""

    EVENT_LEAD = "event_lead", "Recorded by the event lead"
    CORRECTION = "correction", "Corrected by a second, independent event lead"


# Longest cancel, abandon or correction reason (P5.3).
REASON_MAX = 500


class Region(models.TextChoices):
    """Operating regions, the same six the Organizer workspace filters by.

    Derived from the event's country (reference.models.OperatingRegion has the same values).
    """

    NORTH_AMERICA = "north_america", "North America"
    SOUTH_AMERICA = "south_america", "South America"
    EUROPE = "europe", "Europe"
    AFRICA = "africa", "Africa"
    ASIA = "asia", "Asia"
    OCEANIA = "oceania", "Oceania"


class TeamKind(models.TextChoices):
    CLUB = "club", "A club's own team"
    REFERENCE = "reference", "An organizer's reference team"


class LinkStatus(models.TextChoices):
    """D-058 §03: pending → accepted / declined / expired (or withdrawn by the organizer)."""

    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    EXPIRED = "expired", "Expired"
    WITHDRAWN = "withdrawn", "Withdrawn"


class ParticipationStatus(models.TextChoices):
    INVITED = "invited", "Invited"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    REVOKED = "revoked", "Revoked"


def _user(**options):
    """A person who did something; the record stays if the account is deleted (identifiers in audit)."""
    return models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", **options
    )


class Competition(PlatformModel, VersionedModel):
    Status = CompetitionStatus

    # The organizer organization that runs it.
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=120)
    # The column keeps its name and holds the sport's key (SOCCER). No index of its own: lists
    # filter by organization first (competition_org_status).
    sport = models.ForeignKey(
        "reference.Sport",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="sport",
        db_index=False,
        help_text="Sport key from the reference catalogue, e.g. SOCCER (P5.1).",
    )
    country = models.ForeignKey(
        "reference.Country",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="country",
        db_index=False,
        help_text="ISO 3166-1 alpha-2 code of the country the competition is based in.",
    )
    subdivision = models.ForeignKey(
        "reference.Subdivision",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="subdivision",
        db_index=False,
        null=True,
        blank=True,
        help_text="Optional ISO 3166-2 code within the country, e.g. US-CA.",
    )
    time_zone = models.CharField(max_length=64, help_text="IANA name; the competition's dates are local to it.")
    season_label = models.CharField(max_length=60, blank=True, default="")
    description = models.CharField(max_length=1000, blank=True, default="")
    start_date = models.DateField(null=True, blank=True, help_text="Local first day; optional in Draft.")
    end_date = models.DateField(null=True, blank=True, help_text="Local last day; optional in Draft.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    archived_from = models.CharField(max_length=20, choices=ArchivedOutcome.choices, blank=True, default="")
    # Why and when it was canceled (P5.3, Doc 01 §03). Competitions canceled before P5.3 have neither.
    cancel_reason = models.CharField(max_length=REASON_MAX, blank=True, default="")
    canceled_at = models.DateTimeField(null=True, blank=True)
    canceled_by = _user()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=CompetitionStatus.values), name="competition_status_valid"),
            models.CheckConstraint(condition=~Q(time_zone=""), name="competition_time_zone_set"),
            models.CheckConstraint(
                condition=Q(start_date__isnull=True) | Q(end_date__isnull=True) | Q(start_date__lte=F("end_date")),
                name="competition_dates_ordered",
            ),
            # D-055 1.5: both dates are required once the competition is active (and after).
            models.CheckConstraint(
                condition=~Q(status__in=[CompetitionStatus.ACTIVE, CompetitionStatus.COMPLETED])
                | Q(start_date__isnull=False, end_date__isnull=False),
                name="competition_active_has_dates",
            ),
            # An archived competition keeps its outcome; no other state has one.
            models.CheckConstraint(
                condition=Q(status=CompetitionStatus.ARCHIVED, archived_from__in=ArchivedOutcome.values)
                | (~Q(status=CompetitionStatus.ARCHIVED) & Q(archived_from="")),
                name="competition_archived_outcome",
            ),
            # A cancellation keeps its reason and time, also once archived; nothing else has them.
            models.CheckConstraint(
                condition=Q(canceled_at__isnull=True, cancel_reason="")
                | (
                    Q(canceled_at__isnull=False)
                    & ~Q(cancel_reason="")
                    & (
                        Q(status=CompetitionStatus.CANCELED)
                        | Q(status=CompetitionStatus.ARCHIVED, archived_from=ArchivedOutcome.CANCELED)
                    )
                ),
                name="competition_cancel_recorded",
            ),
        ]
        indexes = [models.Index(fields=["organization", "status"], name="competition_org_status")]

    @property
    def owner_organization_id(self) -> int:
        """platform_core.authorization.Resource: the organizer owns its competitions."""
        return self.organization_id

    def __str__(self) -> str:
        return self.name


class VenueRecord(PlatformModel, VersionedModel):
    """A venue an organizer keeps a record of; it can host events before it is on the platform."""

    # No separate index on organization: venuerecord_org_name starts with it.
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="+", db_index=False
    )
    name = models.CharField(max_length=200)
    city = models.CharField(max_length=100)
    country = models.ForeignKey(
        "reference.Country", on_delete=models.PROTECT, related_name="+", db_column="country", db_index=False
    )
    subdivision = models.ForeignKey(
        "reference.Subdivision",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="subdivision",
        db_index=False,
        null=True,
        blank=True,
    )
    time_zone = models.CharField(max_length=64, help_text="IANA name of the venue's local time.")
    # The verified venue organization it was linked to by consent (D-058); empty until then.
    linked_organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    linked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=~Q(time_zone=""), name="venuerecord_time_zone_set"),
            models.CheckConstraint(
                condition=Q(linked_organization__isnull=True, linked_at__isnull=True)
                | Q(linked_organization__isnull=False, linked_at__isnull=False),
                name="venuerecord_link_complete",
            ),
        ]
        indexes = [models.Index(fields=["organization", "name"], name="venuerecord_org_name")]

    @property
    def owner_organization_id(self) -> int:
        return self.organization_id

    def __str__(self) -> str:
        return self.name


class Team(PlatformModel, VersionedModel):
    """A team: a club's own (kind club) or an organizer's reference team (D-062). Fixtures (P6) use teams."""

    Kind = TeamKind

    # The holder: the club for its teams, the organizer for reference teams.
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="+", db_index=False
    )
    name = models.CharField(max_length=200)
    sport = models.ForeignKey(
        "reference.Sport", on_delete=models.PROTECT, related_name="+", db_column="sport", db_index=False
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # A reference team's verified club, linked by consent (D-058); a club's own team has none.
    linked_organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    linked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=TeamKind.values), name="team_kind_valid"),
            models.CheckConstraint(
                condition=Q(kind=TeamKind.REFERENCE) | Q(linked_organization__isnull=True),
                name="team_link_only_for_reference",
            ),
            models.CheckConstraint(
                condition=Q(linked_organization__isnull=True, linked_at__isnull=True)
                | Q(linked_organization__isnull=False, linked_at__isnull=False),
                name="team_link_complete",
            ),
        ]
        indexes = [models.Index(fields=["organization", "name"], name="team_org_name")]

    @property
    def owner_organization_id(self) -> int:
        return self.organization_id

    def __str__(self) -> str:
        return self.name


class Event(PlatformModel, VersionedModel):
    Status = EventStatus
    Region = Region

    # No separate index on competition: event_competition_start starts with it.
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name="events", db_index=False)
    name = models.CharField(max_length=200)
    # The hosting venue organization (D-047), or empty while the venue is only a record.
    venue = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    # The organizer's venue record, when the event was scheduled at one (D-055 1.4).
    venue_record = models.ForeignKey(
        VenueRecord, on_delete=models.PROTECT, related_name="events", null=True, blank=True
    )
    city = models.CharField(max_length=100)
    # The column keeps its name and holds the alpha-2 code; no index of its own (lists filter by
    # competition and start first).
    country = models.ForeignKey(
        "reference.Country",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="country",
        db_index=False,
        help_text="ISO 3166-1 alpha-2 code from the reference data, e.g. US.",
    )
    # Derived from the country when the event is scheduled (never chosen by the caller).
    region = models.CharField(max_length=20, choices=Region.choices)
    time_zone = models.CharField(max_length=64, help_text="IANA name, e.g. Europe/London.")
    starts_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    # The event lead's record of what actually happened (D-057), UTC; written by P5.3's commands.
    actual_start_at = models.DateTimeField(null=True, blank=True)
    actual_start_recorded_at = models.DateTimeField(null=True, blank=True)
    actual_start_recorded_by = _user()
    actual_start_source = models.CharField(max_length=20, choices=TimeSource.choices, blank=True, default="")
    # The IANA zone the time was entered in (D-057); the instant itself is UTC.
    actual_start_zone = models.CharField(max_length=64, blank=True, default="")
    actual_end_at = models.DateTimeField(null=True, blank=True)
    actual_end_recorded_at = models.DateTimeField(null=True, blank=True)
    actual_end_recorded_by = _user()
    actual_end_source = models.CharField(max_length=20, choices=TimeSource.choices, blank=True, default="")
    actual_end_zone = models.CharField(max_length=64, blank=True, default="")
    # Why it was abandoned (started, then stopped), D-057.
    abandon_reason = models.CharField(max_length=REASON_MAX, blank=True, default="")
    # Canceled before it started: why, and when the cancellation took effect (D-057: never a made-up
    # end). Events canceled before P5.3 have neither.
    cancel_reason = models.CharField(max_length=REASON_MAX, blank=True, default="")
    canceled_at = models.DateTimeField(null=True, blank=True)
    canceled_by = _user()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=EventStatus.values), name="event_status_valid"),
            models.CheckConstraint(condition=Q(region__in=Region.values), name="event_region_valid"),
            models.CheckConstraint(
                condition=Q(venue__isnull=False) | Q(venue_record__isnull=False), name="event_has_a_venue"
            ),
            models.CheckConstraint(
                condition=Q(actual_end_at__isnull=True)
                | Q(actual_start_at__isnull=False, actual_end_at__gte=F("actual_start_at")),
                name="event_actual_end_after_start",
            ),
            # Which actual times each state has. Completed events from before D-057 may have none.
            models.CheckConstraint(
                condition=Q(
                    status__in=[EventStatus.DRAFT, EventStatus.SCHEDULED, EventStatus.CANCELED],
                    actual_start_at__isnull=True,
                    actual_end_at__isnull=True,
                )
                | Q(status=EventStatus.IN_PROGRESS, actual_start_at__isnull=False, actual_end_at__isnull=True)
                | Q(status=EventStatus.ABANDONED, actual_start_at__isnull=False, actual_end_at__isnull=False)
                | Q(status=EventStatus.COMPLETED, actual_start_at__isnull=True, actual_end_at__isnull=True)
                | Q(status=EventStatus.COMPLETED, actual_start_at__isnull=False, actual_end_at__isnull=False),
                name="event_actual_times_match_status",
            ),
            models.CheckConstraint(
                condition=Q(actual_start_at__isnull=True, actual_start_recorded_at__isnull=True, actual_start_source="")
                | Q(
                    actual_start_at__isnull=False,
                    actual_start_recorded_at__isnull=False,
                    actual_start_source__in=TimeSource.values,
                ),
                name="event_actual_start_recorded",
            ),
            models.CheckConstraint(
                condition=Q(actual_end_at__isnull=True, actual_end_recorded_at__isnull=True, actual_end_source="")
                | Q(
                    actual_end_at__isnull=False,
                    actual_end_recorded_at__isnull=False,
                    actual_end_source__in=TimeSource.values,
                ),
                name="event_actual_end_recorded",
            ),
            models.CheckConstraint(
                condition=Q(actual_start_at__isnull=True, actual_start_zone="")
                | (Q(actual_start_at__isnull=False) & ~Q(actual_start_zone="")),
                name="event_actual_start_zone",
            ),
            models.CheckConstraint(
                condition=Q(actual_end_at__isnull=True, actual_end_zone="")
                | (Q(actual_end_at__isnull=False) & ~Q(actual_end_zone="")),
                name="event_actual_end_zone",
            ),
            # D-057: abandonment needs a reason; only an abandoned event has one.
            models.CheckConstraint(
                condition=(Q(status=EventStatus.ABANDONED) & ~Q(abandon_reason=""))
                | (~Q(status=EventStatus.ABANDONED) & Q(abandon_reason="")),
                name="event_abandon_reason",
            ),
            models.CheckConstraint(
                condition=Q(canceled_at__isnull=True, cancel_reason="")
                | (Q(canceled_at__isnull=False, status=EventStatus.CANCELED) & ~Q(cancel_reason="")),
                name="event_cancel_recorded",
            ),
        ]
        indexes = [models.Index(fields=["competition", "starts_at"], name="event_competition_start")]

    @property
    def owner_organization_id(self) -> int:
        """platform_core.authorization.Resource: the competition's organizer owns its events."""
        return self.competition.organization_id

    @property
    def venue_name(self) -> str:
        """The hosting venue's name, whether it is an organization or a record."""
        if self.venue is not None:
            return self.venue.name
        return self.venue_record.name if self.venue_record is not None else ""

    def __str__(self) -> str:
        return self.name


class EventParticipation(PlatformModel, VersionedModel):
    """An organization invited to an event; accepted participation opens the event to it (P5.5)."""

    Status = ParticipationStatus

    # No separate index on event: participation_event_organization starts with it.
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="participations", db_index=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INVITED)
    invited_by = _user()
    invited_at = models.DateTimeField()
    responded_by = _user()
    responded_at = models.DateTimeField(null=True, blank=True)
    revoked_by = _user()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "organization"], name="participation_event_organization"),
            models.CheckConstraint(
                condition=Q(status__in=ParticipationStatus.values), name="participation_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(status=ParticipationStatus.INVITED, responded_at__isnull=True, revoked_at__isnull=True)
                | Q(
                    status__in=[ParticipationStatus.ACCEPTED, ParticipationStatus.DECLINED],
                    responded_at__isnull=False,
                    revoked_at__isnull=True,
                )
                | Q(status=ParticipationStatus.REVOKED, revoked_at__isnull=False),
                name="participation_times_match_status",
            ),
        ]

    @property
    def owner_organization_id(self) -> int:
        return self.event.competition.organization_id


class LinkRequest(PlatformModel, VersionedModel):
    """A proposal to link a venue record or reference team to a verified organization (D-058 §03).

    COMP_MANAGER proposes; the organizer's ORG_OWNER (not the proposer) approves; the candidate
    organization's ORG_OWNER accepts or declines. Linking grants no membership or event access.
    """

    Status = LinkStatus

    # The organizer that owns the record. No separate index: linkrequest_org_status starts with it.
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="+", db_index=False
    )
    venue_record = models.ForeignKey(
        VenueRecord, on_delete=models.PROTECT, related_name="link_requests", null=True, blank=True
    )
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="link_requests", null=True, blank=True)
    candidate = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    proposed_by = _user()
    proposed_at = models.DateTimeField()
    approved_by = _user()
    approved_at = models.DateTimeField(null=True, blank=True)
    responded_by = _user()
    responded_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=LinkStatus.values), name="linkrequest_status_valid"),
            models.CheckConstraint(
                condition=Q(venue_record__isnull=False, team__isnull=True)
                | Q(venue_record__isnull=True, team__isnull=False),
                name="linkrequest_one_record",
            ),
            # Separation of duties: the approver is never the proposer.
            models.CheckConstraint(
                condition=Q(approved_by__isnull=True) | Q(proposed_by__isnull=True) | ~Q(approved_by=F("proposed_by")),
                name="linkrequest_approver_not_proposer",
            ),
            models.CheckConstraint(
                condition=Q(approved_at__isnull=False) | Q(approved_by__isnull=True),
                name="linkrequest_approval_complete",
            ),
            models.CheckConstraint(condition=Q(expires_at__gt=F("proposed_at")), name="linkrequest_expires_later"),
            models.CheckConstraint(
                condition=Q(status=LinkStatus.ACCEPTED, approved_at__isnull=False, responded_at__isnull=False)
                | Q(status=LinkStatus.DECLINED, responded_at__isnull=False)
                | Q(
                    status__in=[LinkStatus.PENDING, LinkStatus.EXPIRED, LinkStatus.WITHDRAWN],
                    responded_at__isnull=True,
                ),
                name="linkrequest_times_match_status",
            ),
            # At most one open proposal per record.
            models.UniqueConstraint(
                fields=["venue_record"],
                condition=Q(status=LinkStatus.PENDING, venue_record__isnull=False),
                name="linkrequest_one_pending_venue",
            ),
            models.UniqueConstraint(
                fields=["team"],
                condition=Q(status=LinkStatus.PENDING, team__isnull=False),
                name="linkrequest_one_pending_team",
            ),
        ]
        indexes = [models.Index(fields=["organization", "status"], name="linkrequest_org_status")]

    @property
    def owner_organization_id(self) -> int:
        return self.organization_id
