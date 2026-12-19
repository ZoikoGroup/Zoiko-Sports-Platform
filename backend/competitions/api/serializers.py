"""Request, response and filter shapes of the competitions API."""

from datetime import timedelta
from typing import Any

from rest_framework import serializers

from platform_core.fields import AwareDateTimeField, TimeZoneField
from platform_core.filtering import SearchQueryField

from ..models import Competition, CompetitionStatus, Event, EventStatus, Region

# Longest date range one events request may cover (about a quarter).
EVENTS_MAX_DAYS = 92


class CompetitionInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, help_text="Up to 200 characters, e.g. 'Riverside Invitational Cup'.")
    sport = serializers.CharField(
        max_length=40,
        help_text=(
            "A sport key from GET /api/v1/reference/sports/, e.g. SOCCER or ICE_HOCKEY (any case). "
            "Retired or unknown keys are refused."
        ),
    )


class CompetitionSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    sport = serializers.CharField(source="sport_id", read_only=True, help_text="Sport key, e.g. SOCCER.")
    event_count = serializers.IntegerField(read_only=True, help_text="How many events the competition has.")
    first_event_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="Start of its earliest event (UTC); null without events."
    )
    last_event_at = AwareDateTimeField(
        read_only=True, allow_null=True, help_text="Start of its latest event (UTC); null without events."
    )

    class Meta:
        model = Competition
        fields = [
            "id",
            "name",
            "sport",
            "status",
            "version",
            "created_at",
            "event_count",
            "first_event_at",
            "last_event_at",
        ]
        read_only_fields = fields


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
        help_text="The hosting venue organization (an active organization of kind venue; see GET /api/v1/events/venue-options/)."
    )
    city = serializers.CharField(max_length=100)
    country = serializers.CharField(
        max_length=2,
        help_text=(
            "ISO 3166-1 alpha-2 code from GET /api/v1/reference/countries/, e.g. US. The event's region is "
            "derived from it (a `region` sent by older clients is ignored)."
        ),
    )
    time_zone = TimeZoneField(help_text="The event's IANA time zone, e.g. America/Los_Angeles.")
    starts_at = AwareDateTimeField()


class EventSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    competition_id = serializers.UUIDField(source="competition.public_id", read_only=True)
    competition = serializers.CharField(source="competition.name", read_only=True, help_text="The competition's name.")
    venue_id = serializers.UUIDField(source="venue.public_id", read_only=True)
    venue = serializers.CharField(source="venue.name", read_only=True)
    country = serializers.CharField(source="country_id", read_only=True, help_text="ISO 3166-1 alpha-2 code.")
    region = serializers.ChoiceField(
        choices=Region.choices, read_only=True, help_text="Operating region, derived from the country."
    )
    starts_at = AwareDateTimeField(read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "competition_id",
            "competition",
            "name",
            "venue_id",
            "venue",
            "city",
            "country",
            "region",
            "time_zone",
            "starts_at",
            "status",
            "version",
            "created_at",
        ]
        read_only_fields = fields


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


class VenueFilters(serializers.Serializer):
    q = SearchQueryField(help_text="Part of the venue name, any case.")
