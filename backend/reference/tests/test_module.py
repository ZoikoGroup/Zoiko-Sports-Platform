from django.apps import apps
from django.test import SimpleTestCase


class ModuleSetupTests(SimpleTestCase):
    def test_module_is_installed(self):
        self.assertTrue(apps.is_installed("reference"))
