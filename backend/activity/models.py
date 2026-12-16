"""The activity feed: short, readable lines generated from events (P4.4).

"Casey Club joined Club A as Club coordinator." Each entry is built by the
`activity.feed` consumer from one outbox event and copies that event's
visibility scope (the organization it concerns), so an organization that is not
involved never sees it. `event_id` is unique: a duplicated or replayed event can
never create a second entry.

The feed is the friendly view members see; the audit trail (audit module) is the
restricted compliance record. They are kept apart on purpose.
"""

from django.db import models
from django.db.models import Q

from platform_core.models import PlatformModel

# An event type name, e.g. invitation.accepted: the same format as outbox events
# (outbox.models.EVENT_NAME_FORMAT; repeated here because modules don't import each other's models).
KIND_FORMAT = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"


class ActivityEntry(PlatformModel):
    # The outbox event this entry was built from (idempotency key).
    event_id = models.UUIDField(unique=True)
    # Visibility scope: the organization (public UUID) whose members may see it.
    organization_id = models.UUIDField()
    occurred_at = models.DateTimeField()
    # Event type, e.g. invitation.accepted.
    kind = models.CharField(max_length=120)
    summary = models.CharField(max_length=300)
    # The record the event is about (the event's aggregate), e.g. invitation + its public UUID.
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(kind__regex=KIND_FORMAT), name="activity_kind_format"),
            # A target is a type and an identifier together, or nothing (D-046).
            models.CheckConstraint(
                condition=Q(target_type="", target_id="") | (~Q(target_type="") & ~Q(target_id="")),
                name="activity_target_complete",
            ),
        ]
        indexes = [
            models.Index(fields=["organization_id", "-occurred_at"], name="activity_org_time"),
            # One record's history (GET /activity/?target_type=…&target_id=…).
            models.Index(
                fields=["organization_id", "target_type", "target_id", "-occurred_at"], name="activity_org_target"
            ),
        ]

    def __str__(self) -> str:
        return self.summary
