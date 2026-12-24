from django.apps import apps
from django.test import SimpleTestCase

from outbox.services import consumers


class ModuleSetupTests(SimpleTestCase):
    def test_module_is_installed_and_consumes_its_events(self):
        self.assertTrue(apps.is_installed("notifications"))
        keys = consumers()["notifications.inbox"].event_keys
        self.assertEqual(
            sorted(keys),
            [
                "access_request.created.v1",
                "access_request.decided.v1",
                "competition.activated.v1",
                "competition.canceled.v1",
                "competition.completed.v1",
                "event.canceled.v1",
                "membership.role_changed.v1",
                "membership.status_changed.v1",
                "readiness.check_reviewed.v1",
                "readiness.check_submitted.v1",
                "readiness.update_requested.v1",
            ],
        )
