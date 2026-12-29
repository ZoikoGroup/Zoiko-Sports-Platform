"""Tables of the workitems module: the Action Centre's store (P8.1, Doc 05 §06, D-057).

- WorkItem: one obligation someone must act on. Its identity is the source that raised
  it: (source type, source ID, revision, kind, generation), so a replayed event never
  opens it twice (`unique_work_item_identity`). States (Doc 05 §06):
  open = unassigned, assigned (in progress) or waiting (on a dependency);
  closed = resolved, canceled, superseded, revoked or waived.
  "Overdue" is computed (open and due before now), never stored. The due time comes
  from the source only, never invented (D-057). Priority records the rule and policy
  version that set it (no manual override in the pilot).
- OverdueAnnouncement: the marker that a readiness check's `readiness.check_overdue`
  event was published for one due time (P12.14); unique per check and due time, so
  several workers announce it exactly once.

Items carry IDs and short display text only, never private notes or messages.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from platform_core.models import PlatformModel


class Kind(models.TextChoices):
    # Doc 05 §06. EVENT_EXCEPTION waits for P12.2; sponsorship, media and registration stay out (D-061).
    FIXTURE_REVIEW = "fixture_review", "Fixture review"
    FIXTURE_INFO = "fixture_info", "Fixture information"
    READINESS_REVIEW = "readiness_review", "Readiness review"
    READINESS_CORRECTION = "readiness_correction", "Readiness correction"
    VENUE_UPDATE = "venue_update", "Venue update"
    ACK_REQUIRED = "ack_required", "Acknowledgment required"
    ACCESS_DECISION = "access_decision", "Access decision"


class Priority(models.TextChoices):
    CRITICAL = "critical", "Critical"
    HIGH = "high", "High"
    NORMAL = "normal", "Normal"


class Status(models.TextChoices):
    UNASSIGNED = "unassigned", "Unassigned"
    ASSIGNED = "assigned", "Assigned"
    WAITING = "waiting", "Waiting on dependency"
    RESOLVED = "resolved", "Resolved"
    CANCELED = "canceled", "Canceled"
    SUPERSEDED = "superseded", "Superseded"
    REVOKED = "revoked", "Revoked"
    WAIVED = "waived", "Waived"


OPEN_STATUSES = (Status.UNASSIGNED, Status.ASSIGNED, Status.WAITING)
CLOSED_STATUSES = (Status.RESOLVED, Status.CANCELED, Status.SUPERSEDED, Status.REVOKED, Status.WAIVED)


class WorkItem(PlatformModel):
    Kind = Kind
    Status = Status

    # The accountable organization (public UUID): only its members ever see the item.
    organization_id = models.UUIDField()
    kind = models.CharField(max_length=30, choices=Kind.choices)
    title = models.CharField(max_length=160)
    context = models.CharField(max_length=300, blank=True)
    # Who may act: holders of this permission in the organization; the assignee, if set, owns it.
    permission = models.CharField(max_length=100)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    due_at = models.DateTimeField(null=True, blank=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    priority_rule = models.CharField(max_length=60)
    policy_version = models.CharField(max_length=40)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.UNASSIGNED)
    # Where acting on it leads (a record the organization's workspace can open).
    target_type = models.CharField(max_length=60)
    target_id = models.CharField(max_length=64)
    # What raised it; with kind and generation, its stable identity.
    source_type = models.CharField(max_length=60)
    source_id = models.CharField(max_length=64)
    revision = models.PositiveIntegerField(default=1)
    generation = models.PositiveIntegerField(default=1)
    closed_at = models.DateTimeField(null=True, blank=True)
    # Why it closed (fixed text from the source rule, never free text from users).
    close_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source_type", "source_id", "revision", "kind", "generation"],
                name="unique_work_item_identity",
            ),
            models.CheckConstraint(condition=Q(kind__in=Kind.values), name="work_item_kind_valid"),
            models.CheckConstraint(condition=Q(priority__in=Priority.values), name="work_item_priority_valid"),
            models.CheckConstraint(condition=Q(status__in=Status.values), name="work_item_status_valid"),
            models.CheckConstraint(condition=~Q(title=""), name="work_item_title_set"),
            models.CheckConstraint(condition=~Q(permission=""), name="work_item_permission_set"),
            models.CheckConstraint(condition=Q(revision__gte=1, generation__gte=1), name="work_item_revision_valid"),
            # Closed exactly when it has a closing time.
            models.CheckConstraint(
                condition=(Q(status__in=CLOSED_STATUSES) & Q(closed_at__isnull=False))
                | (Q(status__in=OPEN_STATUSES) & Q(closed_at__isnull=True)),
                name="work_item_closed_has_time",
            ),
            models.CheckConstraint(
                condition=~Q(status=Status.ASSIGNED) | Q(assignee__isnull=False),
                name="work_item_assigned_has_assignee",
            ),
        ]
        indexes = [
            models.Index(fields=["assignee", "status", "due_at"], name="work_item_assignee"),
            models.Index(fields=["organization_id", "kind"], name="work_item_organization"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class OverdueAnnouncement(models.Model):
    """`readiness.check_overdue` was published for this check and due time (P12.14)."""

    check_id = models.UUIDField()
    due_at = models.DateTimeField()
    announced_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["check_id", "due_at"], name="unique_overdue_announcement"),
        ]
        indexes = [models.Index(fields=["due_at"], name="overdue_announcement_due")]

    def __str__(self) -> str:
        return f"{self.check_id} overdue since {self.due_at:%Y-%m-%d %H:%M}"
