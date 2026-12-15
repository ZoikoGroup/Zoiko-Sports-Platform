"""D-046: upgrading an existing feed brings old rows into line before the activity rules apply."""

from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

BEFORE = [("activity", "0002_activity_org_target")]


class ActivityIntegrityMigrationTests(TransactionTestCase):
    # Restore the migrated data (the role catalogue) that TransactionTestCase's flush removes.
    serialized_rollback = True

    def setUp(self):
        self.addCleanup(lambda: self.migrate(self.latest()))

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def latest(self):
        return MigrationExecutor(connection).loader.graph.leaf_nodes()

    def old_entry(self, entries, **values):
        fields = {"kind": "invitation.accepted", "target_type": "invitation", "target_id": str(uuid4())}
        return entries.objects.create(
            public_id=uuid4(),
            event_id=uuid4(),
            organization_id=uuid4(),
            occurred_at=timezone.now(),
            summary="Casey Club joined Club A.",
            **{**fields, **values},
        )

    def test_half_set_targets_are_cleared_and_complete_ones_kept(self):
        entries = self.migrate(BEFORE).get_model("activity", "ActivityEntry")
        complete = self.old_entry(entries)
        no_id = self.old_entry(entries, target_id="")
        no_type = self.old_entry(entries, target_type="")

        new = self.migrate(self.latest()).get_model("activity", "ActivityEntry")
        kept = new.objects.get(pk=complete.pk)
        self.assertEqual((kept.target_type, kept.target_id), ("invitation", complete.target_id))
        for entry in (no_id, no_type):
            cleared = new.objects.get(pk=entry.pk)
            self.assertEqual((cleared.target_type, cleared.target_id, cleared.summary), ("", "", entry.summary))
        self.assertEqual(new.objects.count(), 3)

    def test_a_kind_that_is_not_an_event_name_stops_the_upgrade(self):
        entries = self.migrate(BEFORE).get_model("activity", "ActivityEntry")
        bad = self.old_entry(entries, kind="Invitation Accepted")
        with self.assertRaisesMessage(RuntimeError, str(bad.public_id)):
            self.migrate([("activity", "0003_integrity_rules")])
        entries.objects.filter(pk=bad.pk).delete()  # the operator's fix; then the upgrade runs

    def test_the_rules_can_be_reversed(self):
        self.migrate(BEFORE)
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_constraint WHERE conname = 'activity_kind_format'")
            self.assertIsNone(cursor.fetchone())
        self.migrate(self.latest())
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_constraint WHERE conname = 'activity_target_complete'")
            self.assertIsNotNone(cursor.fetchone())
