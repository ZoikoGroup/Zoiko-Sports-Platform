"""Request and response shapes of the readiness API."""

from rest_framework import serializers

from ..models import CheckState, ReadinessCheck, UpdateRequest
from ..services import MESSAGE_LIMIT, NOTE_LIMIT


class CheckReviewInputSerializer(serializers.Serializer):
    accepted = serializers.BooleanField(help_text="True accepts the evidence; false sends the check back.")
    note = serializers.CharField(
        max_length=NOTE_LIMIT,
        required=False,
        default="",
        allow_blank=True,
        trim_whitespace=True,
        help_text="Why the venue must change it (required when not accepted; ignored when accepted).",
    )


class CheckReviewSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    readiness_id = serializers.UUIDField(source="readiness.public_id", read_only=True)
    state = serializers.ChoiceField(choices=[CheckState.ACCEPTED, CheckState.CHANGES_REQUESTED], read_only=True)

    class Meta:
        model = ReadinessCheck
        fields = ["id", "readiness_id", "title", "state", "note", "reviewed_at"]
        read_only_fields = fields


class UpdateRequestInputSerializer(serializers.Serializer):
    message = serializers.CharField(
        max_length=MESSAGE_LIMIT,
        allow_blank=True,
        trim_whitespace=True,
        help_text="What the venue should update, e.g. 'Upload the renewed fire safety certificate.'",
    )


class UpdateRequestSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    readiness_id = serializers.UUIDField(source="readiness.public_id", read_only=True)

    class Meta:
        model = UpdateRequest
        fields = ["id", "readiness_id", "message", "created_at"]
        read_only_fields = fields
