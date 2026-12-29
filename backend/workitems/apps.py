from django.apps import AppConfig


class WorkitemsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "workitems"

    def ready(self) -> None:
        # Overdue readiness checks are announced from the worker's frequent loop (P12.14);
        # their markers are purged by housekeeping.
        from platform_core import jobs, maintenance

        from .overdue import overdue_job, purge_announcements

        jobs.register("workitems.announce_overdue", overdue_job)
        maintenance.register("workitems.purge_overdue_markers", purge_announcements)
