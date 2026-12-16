"""Email copies of notices (P7.2): off unless NOTIFICATIONS_EMAIL_ENABLED (C07).

The worker runs `send_due()` on every loop (platform_core.jobs). Each due copy is
claimed with SELECT … FOR UPDATE SKIP LOCKED, so several workers never send one twice.
Right before sending it checks again (Doc 04 §07):
- the notice is still active (superseded, retracted or expired → canceled);
- the person is still active and their role in the organization still grants the
  notice's permission (otherwise → canceled).

A send that raises is retried after 1 min, 5 min, 15 min, 1 h and 4 h, then marked
failed. Only the error's class is stored, never addresses or the provider's text.
The email holds the notice's title and short text and a link to sign in: no private
notes, request messages or personal data.
"""

import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from access.selectors import role_permissions
from organizations.selectors import current_role

from .models import DeliveryState, EmailDelivery, NoticeState

logger = logging.getLogger(__name__)

RETRY_DELAYS = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(hours=1),
    timedelta(hours=4),
)
DUE = [DeliveryState.PENDING, DeliveryState.RETRY]


def _still_allowed(delivery: EmailDelivery) -> bool:
    recipient = delivery.recipient
    user = recipient.user
    if user is None or not user.is_active or not user.email:
        return False
    role = current_role(user.pk, recipient.notice.organization_id)
    return role is not None and recipient.permission in role_permissions(role)


def _message(delivery: EmailDelivery) -> tuple[str, str]:
    notice = delivery.recipient.notice
    body = (
        f"{notice.body}\n\n"
        f"Open Zoiko Sports to see it: {settings.FRONTEND_URL}/\n\n"
        "You get this email because your role in this organization covers this work."
    )
    return f"Zoiko Sports: {notice.title}", body


def _send(delivery: EmailDelivery, now: datetime) -> None:
    if delivery.recipient.notice.state != NoticeState.ACTIVE:
        delivery.state, delivery.last_error = DeliveryState.CANCELED, "Notice no longer active."
        return
    if not _still_allowed(delivery):
        delivery.state, delivery.last_error = DeliveryState.CANCELED, "Access lost before sending."
        return
    subject, body = _message(delivery)
    delivery.attempts += 1
    try:
        send_mail(subject, body, None, [delivery.recipient.user.email])  # type: ignore[union-attr]
    except Exception as exc:  # any provider failure is a retry, then a permanent failure
        delivery.last_error = type(exc).__name__[:300]
        if delivery.attempts > len(RETRY_DELAYS):
            delivery.state = DeliveryState.FAILED
            logger.error("Notification email failed delivery=%s attempts=%d", delivery.pk, delivery.attempts)
        else:
            delivery.state = DeliveryState.RETRY
            delivery.next_attempt_at = now + RETRY_DELAYS[delivery.attempts - 1]
            logger.warning("Notification email retry delivery=%s attempt=%d", delivery.pk, delivery.attempts)
    else:
        delivery.state, delivery.submitted_at, delivery.last_error = DeliveryState.SUBMITTED, now, ""


def send_due(batch: int | None = None) -> int:
    """Send (or cancel) up to `batch` due email copies; returns how many were handled."""
    if not settings.NOTIFICATIONS_EMAIL_ENABLED:
        return 0
    now = timezone.now()
    handled = 0
    with transaction.atomic():
        due = list(
            EmailDelivery.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("recipient__notice", "recipient__user")
            .filter(state__in=DUE, next_attempt_at__lte=now)
            .order_by("next_attempt_at", "pk")[: batch or settings.NOTIFICATIONS_EMAIL_BATCH]
        )
        for delivery in due:
            _send(delivery, now)
            delivery.save(update_fields=["state", "attempts", "next_attempt_at", "submitted_at", "last_error"])
            handled += 1
    return handled
