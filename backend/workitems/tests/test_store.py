"""The work-item store (P8.1): stable identity, states, visibility and order (Doc 05 §06, D-057)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from django.db import IntegrityError, transaction
from django.test import TestCase

from access.selectors import permissions_for
from access.tests.golden import Golden, build_golden
from platform_core.errors import ApiError
from platform_core.workspace import WorkspaceContext
from workitems import selectors, services
from workitems.models import Kind, Priority, Status, WorkItem
from workitems.services import ItemSpec

NOW = datetime(2027, 6, 10, 16, 0, tzinfo=UTC)


def context_of(golden: Golden, actor: str) -> WorkspaceContext:
    from organizations.selectors import eligible_contexts

    return next(c for c in eligible_contexts(golden.users[actor]) if not c.is_individual)


class StoreTests(TestCase):
    golden: Golden
    director: WorkspaceContext
    organizer_id: UUID | None

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.director = context_of(cls.golden, "director")
        cls.organizer_id = cls.director.organization_public_id

    def spec(self, source_id: str = "", **overrides) -> ItemSpec:
        values = {
            "organization_id": self.organizer_id,
            "kind": Kind.READINESS_REVIEW,
            "title": "Review crowd safety plan",
            "permission": "readiness.review",
            "source_type": "readiness_check",
            "source_id": source_id or str(uuid4()),
            "target_type": "readiness",
            "target_id": str(uuid4()),
            **overrides,
        }
        return ItemSpec(**values)

    def test_a_replay_returns_the_same_item(self):
        spec = self.spec()
        first, created = services.open_item(spec)
        again, created_again = services.open_item(spec)
        self.assertEqual((created, created_again, first.pk), (True, False, again.pk))
        self.assertEqual(WorkItem.objects.count(), 1)
        self.assertEqual(
            (first.status, first.priority, first.priority_rule, first.policy_version),
            (Status.UNASSIGNED, Priority.NORMAL, "normal.actionable", "D-057.1"),
        )

    def test_a_new_revision_or_generation_is_a_new_item(self):
        source = str(uuid4())
        services.open_item(self.spec(source))
        services.open_item(self.spec(source, revision=2))
        services.open_item(self.spec(source, generation=2))
        services.open_item(self.spec(source, kind=Kind.READINESS_CORRECTION))
        self.assertEqual(WorkItem.objects.filter(source_id=source).count(), 4)

    def test_the_database_refuses_a_duplicate_identity(self):
        item, _ = services.open_item(self.spec())
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkItem.objects.create(
                **{f: getattr(item, f) for f in ("organization_id", "kind", "title", "permission", "source_type")},
                source_id=item.source_id,
                target_type="readiness",
                target_id="x",
                priority_rule="normal.actionable",
                policy_version="D-057.1",
            )

    def test_an_assignee_makes_it_assigned(self):
        item, _ = services.open_item(self.spec(assignee=self.golden.users["director"]))
        self.assertEqual(item.status, Status.ASSIGNED)

    def test_invalid_specs_are_refused(self):
        for overrides, field in [
            ({"kind": "sponsorship"}, "kind"),
            ({"title": "  "}, "title"),
            ({"permission": "nothing.at_all"}, "permission"),
            ({"source_type": ""}, "source"),
        ]:
            with self.subTest(field=field), self.assertRaises(ApiError) as raised:
                services.open_item(self.spec(**overrides))
            self.assertIn(field, raised.exception.fields or {})

    def test_closing_follows_the_source(self):
        source = str(uuid4())
        services.open_item(self.spec(source))
        services.open_item(self.spec(source, kind=Kind.READINESS_CORRECTION))
        closed = services.close_items(
            "readiness_check", source, Status.RESOLVED, reason="Evidence was accepted.", kinds=(Kind.READINESS_REVIEW,)
        )
        self.assertEqual(closed, 1)
        review = WorkItem.objects.get(source_id=source, kind=Kind.READINESS_REVIEW)
        self.assertEqual((review.status, review.close_reason), (Status.RESOLVED, "Evidence was accepted."))
        self.assertIsNotNone(review.closed_at)
        # Closing again changes nothing; an open status is no outcome.
        self.assertEqual(
            services.close_items("readiness_check", source, Status.RESOLVED, kinds=(Kind.READINESS_REVIEW,)), 0
        )
        with self.assertRaises(ValueError):
            services.close_items("readiness_check", source, Status.ASSIGNED)

    def test_people_see_only_items_their_roles_can_act_on(self):
        held = permissions_for(self.director)
        services.open_item(self.spec(title="Mine to act on"))
        other = sorted(
            p
            for p in ("readiness.submit", "readiness.venue_view", "competition.create", "organization.view")
            if p not in held
        )
        if other:
            services.open_item(self.spec(title="Not for me", permission=other[0]))
        venue = context_of(self.golden, "venue_staff")
        services.open_item(self.spec(title="Northfield's", organization_id=venue.organization_public_id))
        titles = list(
            selectors.open_items(self.director, self.golden.users["director"]).values_list("title", flat=True)
        )
        self.assertEqual(titles, ["Mine to act on"])
        self.assertFalse(selectors.open_items(None, self.golden.users["director"]).exists())

    def test_an_item_assigned_to_me_shows_even_without_its_permission(self):
        venue = context_of(self.golden, "venue_staff")
        services.open_item(
            self.spec(
                title="Assigned to me",
                organization_id=venue.organization_public_id,
                permission="readiness.review",
                assignee=self.golden.users["venue_staff"],
            )
        )
        titles = selectors.open_items(venue, self.golden.users["venue_staff"]).values_list("title", flat=True)
        self.assertIn("Assigned to me", list(titles))

    def test_order_is_priority_then_overdue_then_due_then_age(self):
        def item(title: str, due: datetime | None, priority: str = Priority.NORMAL) -> None:
            created, _ = services.open_item(self.spec(title=title, due_at=due))
            WorkItem.objects.filter(pk=created.pk).update(priority=priority)

        item("normal, no due time", None)
        item("normal, due later", NOW + timedelta(days=2))
        item("normal, due soon", NOW + timedelta(hours=3))
        item("normal, overdue", NOW - timedelta(hours=1))
        item("high, due later", NOW + timedelta(days=3), Priority.HIGH)
        rows = list(selectors.open_items(self.director, self.golden.users["director"], now=NOW))
        self.assertEqual(
            [r.title for r in rows],
            ["high, due later", "normal, overdue", "normal, due soon", "normal, due later", "normal, no due time"],
        )
        self.assertEqual([getattr(r, "overdue") for r in rows], [False, True, False, False, False])  # noqa: B009
        self.assertTrue(selectors.is_overdue(rows[1], NOW))
        services.close_items("readiness_check", rows[1].source_id, Status.RESOLVED)
        rows[1].refresh_from_db()
        self.assertFalse(selectors.is_overdue(rows[1], NOW))
