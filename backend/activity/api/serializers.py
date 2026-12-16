"""Request and response shapes of the activity API."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from ..models import ActivityEntry
from ..services import SUBSCRIPTIONS

_TYPES = sorted(event.name for event in SUBSCRIPTIONS)
# A family ("invitation") or one event type ("invitation.accepted"), for every event the feed reads.
KIND_CHOICES = sorted({name.split(".")[0] for name in _TYPES}) + _TYPES


class ActivityFilters(serializers.Serializer):
    kind = serializers.MultipleChoiceField(
        choices=KIND_CHOICES,
        required=False,
        help_text=(
            "Only these kinds; repeat for several (kind=invitation&kind=membership). A family "
            "(invitation) matches every event type in it; a full type (invitation.accepted) only itself."
        ),
    )
    target_type = serializers.CharField(
        required=False, max_length=60, help_text="With target_id: one record's history, e.g. invitation."
    )
    target_id = serializers.CharField(
        required=False, max_length=64, help_text="With target_type: the record's public ID."
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if ("target_type" in attrs) != ("target_id" in attrs):
            missing = "target_id" if "target_type" in attrs else "target_type"
            raise serializers.ValidationError({missing: ["Give target_type and target_id together."]})
        return attrs


class ActivityTargetSerializer(serializers.Serializer):
    type = serializers.CharField(help_text="What kind of record, e.g. invitation, membership, organization.")
    id = serializers.CharField(help_text="The record's public ID.")


class ActivityEntrySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    kind = serializers.CharField(help_text="Event type the entry was built from, e.g. invitation.accepted.")
    summary = serializers.CharField(help_text="One readable line, e.g. 'Casey Club joined Club A as Club coordinator.'")
    target = serializers.SerializerMethodField(help_text="The record the entry is about; null if none.")

    class Meta:
        model = ActivityEntry
        fields = ["id", "occurred_at", "kind", "summary", "target"]
        read_only_fields = fields

    @extend_schema_field(ActivityTargetSerializer(allow_null=True))
    def get_target(self, entry: ActivityEntry) -> dict[str, str] | None:
        if not entry.target_type:
            return None
        return {"type": entry.target_type, "id": entry.target_id}
