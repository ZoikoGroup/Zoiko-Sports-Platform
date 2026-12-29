from django.apps import apps
from django.test import SimpleTestCase

from platform_core import jobs


class ModuleSetupTests(SimpleTestCase):
    def test_module_is_installed(self):
        # Add "workitems" to INSTALLED_APPS in config/settings.py.
        self.assertTrue(apps.is_installed("workitems"))

    def test_the_overdue_job_is_registered(self):
        self.assertIn("workitems.announce_overdue", jobs.registered())
