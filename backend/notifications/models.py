"""Tables of the notifications module (P7, Doc 04, D-054).

Doc 04 keeps four states apart, so each lives in its own place:
- Notice: what happened, built once per source event and rule (`unique_notice_per_event_rule`).
  Its state: active → superseded (a newer notice about the same source and rule), retracted
  or expired. `revision` counts the notices about that source and rule (1, 2, …).
- Recipient: one person's copy, in one organization workspace, with their read state.
  A recipient with no user is the "no eligible recipient" row: nobody could be told, and
  that stays visible (Doc 04 keeps the denominator).
- Acknowledgment: only for rules that ask for one. Pending → acknowledged, or waived,
  superseded or revoked. Overdue is derived from `due_at`, never stored. Bound to the
  notice's revision, the person, the organization and the policy version.
- EmailDelivery: the email copy of a recipient's notice (off by default, C07). Pending →
  submitted, or retry → … → failed; canceled when the person lost access or the notice
  was superseded before sending.
- NotificationPreference: a person's choice per category and channel (P7.5 part 2); no row
  means the category's default (notifications.preferences).

Notices carry IDs and short display text only: no private notes, messages or personal
data (Doc 04 §07). The text is fixed when the notice is created.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from platform_core.models import PlatformModel


class Priority(models.TextChoices):
    CRITICAL = "critical", "Critical"
    HIGH = "high", "High"
    NORMAL = "normal", "Normal"
    INFO = "info", "Info"


class NoticeState(models.TextChoices):
    ACTIVE = "active", "Active"
    SUPERSEDED = "superseded", "Superseded"
    RETRACTED = "retracted", "Retracted"
    EXPIRED = "expired", "Expired"


class AcknowledgmentState(models.TextChoices):
    PENDING = "pending", "Pending"
    ACKNOWLEDGED = "acknowledged", "Acknowledged"
    WAIVED = "waived", "Waived"
    SUPERSEDED = "superseded", "Superseded"
    REVOKED = "revoked", "Revoked"


class DeliveryState(models.TextChoices):
    PENDING = "pending", "Pending"
    RETRY = "retry", "Temporary failure, retry scheduled"
    SUBMITTED = "submitted", "Submitted"
    FAILED = "failed", "Permanent failure"
    CANCELED = "canceled", "Canceled"


class Notice(PlatformModel):
    State = NoticeState

    # The outbox event and the rule that built it: one notice per pair (replays are harmless).
    event_id = models.UUIDField()
    rule = models.CharField(max_length=80)
    policy_version = models.CharField(max_length=40)
    priority = models.CharField(max_length=10, choices=Priority.choices)
    state = models.CharField(max_length=12, choices=NoticeState.choices, default=NoticeState.ACTIVE)
    # The organization workspace (public UUID) whose members are told.
    organization_id = models.UUIDField()
    # What the notice is about (supersession key), and its revision for that rule.
    source_type = models.CharField(max_length=60)
    source_id = models.CharField(max_length=64)
    revision = models.PositiveIntegerField(default=1)
    # Where opening it leads (a record the recipient's workspace can open).
    target_type = models.CharField(max_length=60)
    target_id = models.CharField(max_length=64)
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=500, blank=True)
    requires_acknowledgment = models.BooleanField(default=False)
    occurred_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event_id", "rule"], name="unique_notice_per_event_rule"),
            models.CheckConstraint(condition=Q(priority__in=Priority.values), name="notice_priority_valid"),
            models.CheckConstraint(condition=Q(state__in=NoticeState.values), name="notice_state_valid"),
            models.CheckConstraint(condition=Q(revision__gte=1), name="notice_revision_valid"),
            models.CheckConstraint(condition=~Q(title=""), name="notice_title_valid"),
        ]
        indexes = [
            models.Index(fields=["organization_id", "source_type", "source_id", "rule"], name="notice_source"),
        ]

    def __str__(self) -> str:
        return self.title


class Recipient(PlatformModel):
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="recipients", db_index=False)
    # Null: nobody held the permission when the notice was built ("no eligible recipient").
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    # The permission the person needed to be told; reading needs it still (re-checked per request).
    permission = models.CharField(max_length=100)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["notice", "user"], name="unique_recipient_per_notice"),
            models.UniqueConstraint(
                fields=["notice"], condition=Q(user__isnull=True), name="one_unreached_row_per_notice"
            ),
        ]
        indexes = [models.Index(fields=["user", "-created_at"], name="recipient_inbox")]

    def __str__(self) -> str:
        return f"{self.notice} → {self.user_id or 'nobody'}"


class Acknowledgment(PlatformModel):
    """The receipt: its public ID is the receipt ID the person sees (WF-04E)."""

    State = AcknowledgmentState

    recipient = models.OneToOneField(Recipient, on_delete=models.CASCADE, related_name="acknowledgment")
    state = models.CharField(max_length=12, choices=AcknowledgmentState.choices, default=AcknowledgmentState.PENDING)
    # The notice revision this acknowledgment is for, and the policy that asked for it.
    revision = models.PositiveIntegerField()
    policy_version = models.CharField(max_length=40)
    # No deadline is invented: null until a rule sets one (Doc 04 §05, C07).
    due_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    # The role the person acted with when they confirmed.
    role = models.CharField(max_length=60, blank=True)
    # Why it was waived, superseded or revoked (fixed text, never free text from users).
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(state__in=AcknowledgmentState.values), name="acknowledgment_state_valid"
            ),
            models.CheckConstraint(
                condition=~Q(state=AcknowledgmentState.ACKNOWLEDGED) | Q(acknowledged_at__isnull=False),
                name="acknowledgment_acknowledged_has_time",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.recipient} ({self.state})"


class Channel(models.TextChoices):
    IN_APP = "in_app", "In-app"
    EMAIL = "email", "Email"


class NotificationPreference(models.Model):
    """A person's choice for one category and channel (notifications.preferences). No row: the default."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+", db_index=False)
    category = models.CharField(max_length=40)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    enabled = models.BooleanField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Also the index for reading one person's choices (user first).
            models.UniqueConstraint(fields=["user", "category", "channel"], name="unique_notification_preference"),
            models.CheckConstraint(
                condition=Q(channel__in=Channel.values), name="notification_preference_channel_valid"
            ),
            models.CheckConstraint(condition=~Q(category=""), name="notification_preference_category_set"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} {self.category}/{self.channel}: {'on' if self.enabled else 'off'}"


class EmailDelivery(models.Model):
    State = DeliveryState

    recipient = models.OneToOneField(Recipient, on_delete=models.CASCADE, related_name="email")
    state = models.CharField(max_length=10, choices=DeliveryState.choices, default=DeliveryState.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    # The error class only (no addresses or provider text): Doc 04 §07.
    last_error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(state__in=DeliveryState.values), name="email_delivery_state_valid"),
            models.CheckConstraint(
                condition=~Q(state=DeliveryState.SUBMITTED) | Q(submitted_at__isnull=False),
                name="email_delivery_submitted_has_time",
            ),
        ]
        indexes = [
            models.Index(
                fields=["next_attempt_at"],
                condition=Q(state__in=[DeliveryState.PENDING, DeliveryState.RETRY]),
                name="email_delivery_due",
            )
        ]

    def __str__(self) -> str:
        return f"Email for {self.recipient} ({self.state})"
