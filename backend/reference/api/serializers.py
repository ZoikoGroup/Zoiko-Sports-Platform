"""Response and filter shapes of the reference API."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .. import selectors
from ..models import Country, OperatingRegion, ParticipantModel, Sport, Status, SubdivisionCategory


class IncludeRetiredFilter(serializers.Serializer):
    include_retired = serializers.BooleanField(
        required=False, default=False, help_text="Also list retired codes (for showing old records)."
    )


class TimeZoneFilter(serializers.Serializer):
    country = serializers.RegexField(
        r"^[A-Za-z]{2}$", required=False, help_text="Only the zones listed for this ISO 3166-1 alpha-2 country."
    )


class SportSerializer(serializers.ModelSerializer):
    participant_model = serializers.ChoiceField(choices=ParticipantModel.choices, read_only=True)
    status = serializers.ChoiceField(choices=Status.choices, read_only=True)
    aliases = serializers.ListField(child=serializers.CharField(), read_only=True)
    enabled = serializers.BooleanField(
        read_only=True, help_text="Enabled for activation: the pilot sports (D-055). Others can be chosen for drafts."
    )

    class Meta:
        model = Sport
        fields = ["key", "label", "aliases", "participant_model", "status", "enabled", "effective_from"]
        read_only_fields = fields


class RegionRefSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True, help_text="UN M49 code, leading zeros kept, e.g. 019.")
    name = serializers.CharField(read_only=True)


class CountrySerializer(serializers.ModelSerializer):
    region = RegionRefSerializer(read_only=True, allow_null=True)
    sub_region = RegionRefSerializer(read_only=True, allow_null=True)
    intermediate_region = RegionRefSerializer(read_only=True, allow_null=True)
    operating_region = serializers.SerializerMethodField(
        help_text="The Organizer workspace's region, derived from M49; null where M49 gives none."
    )
    status = serializers.ChoiceField(choices=Status.choices, read_only=True)
    enabled = serializers.BooleanField(read_only=True, help_text="Enabled for live creation (D-055: US only).")
    time_zones = serializers.SerializerMethodField(help_text="IANA zones listed for the country (a selection aid).")

    class Meta:
        model = Country
        fields = [
            "code",
            "alpha3",
            "numeric",
            "name",
            "region",
            "sub_region",
            "intermediate_region",
            "operating_region",
            "status",
            "enabled",
            "time_zones",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.ChoiceField(choices=OperatingRegion.choices, allow_null=True))
    def get_operating_region(self, country: Country) -> str | None:
        return country.operating_region or None

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_time_zones(self, country: Country) -> list[str]:
        return selectors.time_zones_for(country.code)


class SubdivisionSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True, help_text="ISO 3166-2 code, e.g. US-CA.")
    name = serializers.CharField(read_only=True)
    category = serializers.ChoiceField(choices=SubdivisionCategory.choices, read_only=True)


class CountryDetailSerializer(CountrySerializer):
    subdivisions = serializers.SerializerMethodField(
        help_text="Active ISO 3166-2 subdivisions; [] where none are imported."
    )

    class Meta(CountrySerializer.Meta):
        fields = [*CountrySerializer.Meta.fields, "subdivisions"]
        read_only_fields = fields

    @extend_schema_field(SubdivisionSerializer(many=True))
    def get_subdivisions(self, country: Country) -> list[dict[str, Any]]:
        return list(SubdivisionSerializer(selectors.subdivisions(country.code), many=True).data)


class SportListSerializer(serializers.Serializer):
    version = serializers.CharField(help_text="Version of the sports dataset, e.g. doc14-v1.0.")
    results = SportSerializer(many=True)


class CountryListSerializer(serializers.Serializer):
    version = serializers.CharField(help_text="Version of the countries dataset (its retrieval date).")
    results = CountrySerializer(many=True)


class TimeZoneSerializer(serializers.Serializer):
    name = serializers.CharField(help_text="IANA name, e.g. America/Los_Angeles.")
    countries = serializers.ListField(child=serializers.CharField(), help_text="Countries that list the zone.")


class TimeZoneListSerializer(serializers.Serializer):
    version = serializers.CharField(help_text="IANA release, e.g. 2026f.")
    results = TimeZoneSerializer(many=True)
