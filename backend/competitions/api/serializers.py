"""Request and response shapes of the competitions API."""

from rest_framework import serializers

from platform_core.fields import AwareDateTimeField, TimeZoneField

from ..models import Competition, Event, Region


class CompetitionInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, help_text="Up to 200 characters, e.g. 'Riverside Invitational Cup'.")
    sport = serializers.CharField(
        max_length=40,
        help_text=(
            "Sport code: lower case letters, digits and underscores, e.g. football or ice_hockey "
            "(the agreed sports list is company decision C02)."
        ),
    )


class CompetitionSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = Competition
        fields = ["id", "name", "sport", "status", "version", "created_at"]
        read_only_fields = fields


class EventInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, help_text="Up to 200 characters, e.g. 'Riverside Cup: Opening Round'.")
    venue_id = serializers.UUIDField(help_text="The hosting venue organization (an active organization of kind venue).")
    city = serializers.CharField(max_length=100)
    country = serializers.CharField(max_length=2, help_text="ISO 3166-1 alpha-2 code, e.g. GB.")
    region = serializers.ChoiceField(choices=Region.choices)
    time_zone = TimeZoneField(help_text="The event's IANA time zone, e.g. America/Los_Angeles.")
    starts_at = AwareDateTimeField()


class EventSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    competition_id = serializers.UUIDField(source="competition.public_id", read_only=True)
    venue_id = serializers.UUIDField(source="venue.public_id", read_only=True)
    venue = serializers.CharField(source="venue.name", read_only=True)
    starts_at = AwareDateTimeField(read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "competition_id",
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
