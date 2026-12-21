"""Request, response and filter shapes of the competitions API."""

from datetime import timedelta
from typing import Any

from rest_framework import serializers

from platform_core.concurrency import VersionField
from platform_core.fields import AwareDateTimeField, TimeZoneField
from platform_core.filtering import SearchQueryField

from .. import lifecycle
from ..models import REASON_MAX, Competition, CompetitionStatus, Event, EventStatus, Region, Team, VenueRecord

# Longest date range one events request may cover (about a quarter).
EVENTS_MAX_DAYS = 92

COUNTRY_HELP = "ISO 3166-1 alpha-2 code from GET /api/v1/reference/countries/, e.g. US."
SUBDIVISION_HELP = "Optional ISO 3166-2 code of that country from GET /api/v1/reference/countries/{code}/, e.g. US-CA."


class CompetitionInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, help_text="1-120 characters, e.g. 'Riverside Invitational Cup'.")
    sport = serializers.CharField(
        max_length=40,
        help_text=(
            "A sport key from GET /api/v1/reference/sports/, e.g. SOCCER or ICE_HOCKEY (any case). "
            "Retired or unknown keys are refused."
        ),
    )
    country = serializers.CharField(max_length=2, help_text=f"The country the competition is based in. {COUNTRY_HELP}")
    subdivision = serializers.CharField(max_length=6, required=False, allow_blank=True, help_text=SUBDIVISION_HELP)
    time_zone = TimeZoneField(help_text="The competition's IANA time zone; its dates are local to it.")
    season_label = serializers.CharField(
        max_length=60, required=False, allow_blank=True, help_text="Optional, e.g. '2027 Spring'."
    )
    description = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    start_date = serializers.DateField(required=False, allow_null=True, help_text="Local first day; optional in Draft.")
    end_date = serializers.DateField(
        required=False, allow_null=True, help_text="Local last day, on or after start_date; optional in Draft."
    )


class CompetitionSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    sport = serializers.CharField(source="sport_id", read_only=True, help_text="Sport key, e.g. SOCCER.")
    country = serializers.CharField(source="country_id", read_only=True, help_text="ISO 3166-1 alpha-2 code.")
    subdivision = serializers.CharField(
        source="subdivision_id", read_only=True, allow_null=True, help_text="ISO 3166-2 code, or null."
    )
    status = serializers.ChoiceField(choices=CompetitionStatus.choices, read_only=True)
    event_count = serializers.IntegerField(read_only=True, help_text="How many events the competition has.")
    first_event_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="Start of its earliest event (UTC); null without events."
    )
    last_event_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="Start of its latest event (UTC); null without events."
    )
    canceled_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="When it was canceled (UTC); null otherwise or before P5.3."
    )
    actions = serializers.SerializerMethodField(
        help_text=(
            "The status moves its status allows next (activate, complete, cancel, archive), whatever the "
            "caller's permissions; guards such as dates are checked when one is tried."
        )
    )

    class Meta:
        model = Competition
        fields = [
            "id",
            "name",
            "sport",
            "country",
            "subdivision",
            "time_zone",
            "season_label",
            "description",
            "start_date",
            "end_date",
            "status",
            "archived_from",
            "cancel_reason",
            "canceled_at",
            "actions",
            "version",
            "created_at",
            "event_count",
            "first_event_at",
            "last_event_at",
        ]
        read_only_fields = fields

    def get_actions(self, competition: Competition) -> list[str]:
        return lifecycle.allowed_actions("competition", competition.status)


class CompetitionFilters(serializers.Serializer):
    q = SearchQueryField(help_text="Part of the competition name, any case.")
    sport = serializers.CharField(required=False, max_length=40, help_text="Sport key, any case, e.g. ICE_HOCKEY.")
    status = serializers.ChoiceField(choices=CompetitionStatus.choices, required=False)
    region = serializers.ChoiceField(
        choices=Region.choices, required=False, help_text="Competitions with at least one event in this region."
    )


class EventInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, help_text="Up to 200 characters, e.g. 'Riverside Cup: Opening Round'.")
    venue_id = serializers.UUIDField(
        required=False,
        allow_null=True,
        help_text=(
            "A hosting venue organization (see GET /api/v1/events/venue-options/). Give this or "
            "venue_record_id, not both."
        ),
    )
    venue_record_id = serializers.UUIDField(
        required=False,
        allow_null=True,
        help_text="One of your organization's venue records (see GET /api/v1/venue-records/), for a venue not on the platform.",
    )
    city = serializers.CharField(max_length=100)
    country = serializers.CharField(
        max_length=2,
        help_text=f"{COUNTRY_HELP} The event's region is derived from it (a `region` sent by older clients is ignored).",
    )
    time_zone = TimeZoneField(help_text="The event's IANA time zone, e.g. America/Los_Angeles.")
    starts_at = AwareDateTimeField(
        help_text="The start with its UTC offset; its local day must fall within the competition's dates, if set."
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if bool(attrs.get("venue_id")) == bool(attrs.get("venue_record_id")):
            message = "Give one venue: venue_id (a venue organization) or venue_record_id (one of your venue records)."
            raise serializers.ValidationError({"venue_id": [message]})
        return attrs


class EventSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    competition_id = serializers.UUIDField(source="competition.public_id", read_only=True)
    competition = serializers.CharField(source="competition.name", read_only=True, help_text="The competition's name.")
    venue_id = serializers.UUIDField(
        source="venue.public_id",
        read_only=True,
        allow_null=True,
        help_text="The hosting venue organization; null while the venue is only a venue record.",
    )
    venue_record_id = serializers.UUIDField(
        source="venue_record.public_id",
        read_only=True,
        allow_null=True,
        help_text="The organizer's venue record the event was scheduled at, or null.",
    )
    venue = serializers.CharField(source="venue_name", read_only=True, help_text="The hosting venue's name.")
    country = serializers.CharField(source="country_id", read_only=True, help_text="ISO 3166-1 alpha-2 code.")
    region = serializers.ChoiceField(
        choices=Region.choices, read_only=True, help_text="Operating region, derived from the country."
    )
    status = serializers.ChoiceField(choices=EventStatus.choices, read_only=True)
    starts_at = AwareDateTimeField(read_only=True)
    actual_start_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="When it actually started (UTC), as the event lead recorded it."
    )
    actual_end_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="When it actually ended (UTC), as the event lead recorded it."
    )
    actual_start_source = serializers.CharField(
        read_only=True, help_text="event_lead or correction (a second, independent event lead); empty before a start."
    )
    actual_end_source = serializers.CharField(
        read_only=True, help_text="event_lead or correction; empty before an end."
    )
    actual_start_zone = serializers.CharField(read_only=True, help_text="The IANA zone the start was entered in.")
    actual_end_zone = serializers.CharField(read_only=True, help_text="The IANA zone the end was entered in.")
    canceled_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="When its cancellation took effect (UTC); never an end time."
    )
    actions = serializers.SerializerMethodField(
        help_text="The status moves its status allows next (schedule, start, complete, abandon, cancel)."
    )

    class Meta:
        model = Event
        fields = [
            "id",
            "competition_id",
            "competition",
            "name",
            "venue_id",
            "venue_record_id",
            "venue",
            "city",
            "country",
            "region",
            "time_zone",
            "starts_at",
            "status",
            "actual_start_at",
            "actual_end_at",
            "actual_start_source",
            "actual_end_source",
            "actual_start_zone",
            "actual_end_zone",
            "abandon_reason",
            "cancel_reason",
            "canceled_at",
            "actions",
            "version",
            "created_at",
        ]
        read_only_fields = fields

    def get_actions(self, event: Event) -> list[str]:
        return lifecycle.allowed_actions("event", event.status)


class EventFilters(serializers.Serializer):
    """GET /api/v1/events/?from=2027-03-01&to=2027-03-07: local start dates, both ends included."""

    competition = serializers.UUIDField(required=False, help_text="Only this competition's events.")
    region = serializers.ChoiceField(choices=Region.choices, required=False)
    status = serializers.ChoiceField(choices=EventStatus.choices, required=False)

    def get_fields(self) -> dict[str, serializers.Field]:
        # "from" is a Python keyword, so these two are added here rather than declared above.
        fields = super().get_fields()
        fields["from"] = serializers.DateField(help_text="First local start date (YYYY-MM-DD), included.")
        fields["to"] = serializers.DateField(
            help_text=f"Last local start date (YYYY-MM-DD), included; at most {EVENTS_MAX_DAYS} days after `from`."
        )
        return fields

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["to"] < attrs["from"]:
            raise serializers.ValidationError({"to": ["Must be on or after `from`."]})
        if attrs["to"] - attrs["from"] > timedelta(days=EVENTS_MAX_DAYS - 1):
            raise serializers.ValidationError({"to": [f"Ask for at most {EVENTS_MAX_DAYS} days at a time."]})
        return attrs


class VenueOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    name = serializers.CharField(read_only=True)
    country = serializers.SerializerMethodField(help_text="ISO 3166-1 alpha-2 code, when the venue has registered one.")

    def get_country(self, venue: Any) -> str | None:
        return venue.jurisdiction[:2].upper() or None


class NameFilters(serializers.Serializer):
    q = SearchQueryField(help_text="Part of the name, any case.")


# Kept under its old name: the venue options endpoint's filters.
VenueFilters = NameFilters


class LinkedFieldsMixin(serializers.Serializer):
    linked_organization_id = serializers.UUIDField(
        source="linked_organization.public_id",
        read_only=True,
        allow_null=True,
        help_text="The verified organization it was linked to by consent (D-058), or null.",
    )
    linked_at = AwareDateTimeField(read_only=True, allow_null=True)


class VenueRecordInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, help_text="The venue's name, e.g. 'Mission Park Field'.")
    city = serializers.CharField(max_length=100)
    country = serializers.CharField(max_length=2, help_text=COUNTRY_HELP)
    subdivision = serializers.CharField(max_length=6, required=False, allow_blank=True, help_text=SUBDIVISION_HELP)
    time_zone = TimeZoneField(help_text="The venue's IANA time zone.")


class VenueRecordSerializer(LinkedFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    country = serializers.CharField(source="country_id", read_only=True, help_text="ISO 3166-1 alpha-2 code.")
    subdivision = serializers.CharField(source="subdivision_id", read_only=True, allow_null=True)

    class Meta:
        model = VenueRecord
        fields = [
            "id",
            "name",
            "city",
            "country",
            "subdivision",
            "time_zone",
            "linked_organization_id",
            "linked_at",
            "version",
            "created_at",
        ]
        read_only_fields = fields


class TeamInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, help_text="The team's name, e.g. 'Harbour City FC U18'.")
    sport = serializers.CharField(max_length=40, help_text="A sport key from GET /api/v1/reference/sports/.")


class TeamSerializer(LinkedFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    sport = serializers.CharField(source="sport_id", read_only=True, help_text="Sport key, e.g. SOCCER.")
    kind = serializers.ChoiceField(
        choices=Team.Kind.choices,
        read_only=True,
        help_text="club: a club's own team; reference: an organizer's record of a team not on the platform.",
    )

    class Meta:
        model = Team
        fields = ["id", "name", "sport", "kind", "linked_organization_id", "linked_at", "version", "created_at"]
        read_only_fields = fields


class TeamFilters(NameFilters):
    sport = serializers.CharField(required=False, max_length=40, help_text="Sport key, any case.")


# --- Lifecycle commands (P5.3) ---------------------------------------------------------

REASON_HELP = f"Why, in 1-{REASON_MAX} characters; kept with the record and in the audit trail."
ZONE_HELP = "The IANA zone the time was entered in; the event's own zone when left out."


class VersionInputSerializer(serializers.Serializer):
    version = VersionField()


class CompetitionCancelInputSerializer(VersionInputSerializer):
    reason = serializers.CharField(max_length=REASON_MAX, help_text=REASON_HELP)
    open_events = serializers.IntegerField(
        min_value=0,
        help_text=(
            "How many not-yet-started events the cancel preview showed (GET .../cancel-preview/); if that "
            "number changed since, the request answers 409 impact_changed."
        ),
    )


class EventTimeInputSerializer(VersionInputSerializer):
    at = AwareDateTimeField(
        required=False,
        allow_null=True,
        help_text="When it happened, with its UTC offset; now when left out. Never in the future.",
    )
    time_zone = TimeZoneField(required=False, help_text=ZONE_HELP)


class EventAbandonInputSerializer(EventTimeInputSerializer):
    reason = serializers.CharField(max_length=REASON_MAX, help_text=REASON_HELP)


class EventCancelInputSerializer(VersionInputSerializer):
    reason = serializers.CharField(max_length=REASON_MAX, help_text=REASON_HELP)
    effective_at = AwareDateTimeField(
        required=False,
        allow_null=True,
        help_text="When the cancellation takes effect, with its UTC offset; now when left out. Never in the future.",
    )


class EventCorrectionInputSerializer(VersionInputSerializer):
    reason = serializers.CharField(max_length=REASON_MAX, help_text=REASON_HELP)
    actual_start_at = AwareDateTimeField(required=False, allow_null=True, help_text="The corrected actual start.")
    actual_end_at = AwareDateTimeField(required=False, allow_null=True, help_text="The corrected actual end.")
    time_zone = TimeZoneField(required=False, help_text=ZONE_HELP)


class EventBriefSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    name = serializers.CharField(read_only=True)
    status = serializers.ChoiceField(choices=EventStatus.choices, read_only=True)
    starts_at = AwareDateTimeField(read_only=True)


class CancelImpactSerializer(serializers.Serializer):
    competition_id = serializers.UUIDField(read_only=True)
    status = serializers.ChoiceField(choices=CompetitionStatus.choices, read_only=True)
    can_cancel = serializers.BooleanField(
        read_only=True, help_text="False when the status can't be canceled or an event is in progress."
    )
    open_events = serializers.IntegerField(read_only=True, help_text="Repeat this number in the cancel request.")
    events_to_cancel = EventBriefSerializer(
        many=True, read_only=True, help_text="Not started (Draft, Scheduled): each is canceled with the competition."
    )
    blocking_events = EventBriefSerializer(
        many=True, read_only=True, help_text="In progress: the competition can't be canceled until they end."
    )
    finished_events = serializers.IntegerField(
        read_only=True, help_text="Completed, abandoned or canceled events, which stay as they are."
    )
