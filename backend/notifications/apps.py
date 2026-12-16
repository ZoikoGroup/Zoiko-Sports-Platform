from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "notifications"

    def ready(self) -> None:
        # Notices are built by consuming outbox events (P7.1); email copies are sent by
        # the worker's frequent jobs (P7.2), only when NOTIFICATIONS_EMAIL_ENABLED is on.
        from outbox.services import subscribe
        from platform_core import jobs

        from .email import send_due
        from .services import CONSUMER, SUBSCRIPTIONS, handle

        subscribe(CONSUMER, SUBSCRIPTIONS, handle)
        jobs.register("notifications.send_email", send_due)
