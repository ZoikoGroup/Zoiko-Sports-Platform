"""Access requests and invitations with several roles (P12.3, D-058, D-062).

- InvitationRole: the roles an invitation gives; each existing invitation gets its primary role.
- AccessRequest and AccessRequestRole: privileged grants waiting for a second owner, members
  asking for a role, and ownership transfers.
"""

import uuid

import django.db.models.deletion
import django.db.models.functions.text
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def invitation_roles(apps, schema_editor):
    Invitation = apps.get_model("organizations", "Invitation")
    InvitationRole = apps.get_model("organizations", "InvitationRole")
    InvitationRole.objects.bulk_create(
        InvitationRole(invitation_id=pk, role_id=role) for pk, role in Invitation.objects.values_list("pk", "role")
    )


class Migration(migrations.Migration):
    dependencies = [
        ("access", "0006_lifecycle_permissions"),
        ("organizations", "0007_doc08_role_mapping"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AccessRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("role_change", "Privileged role change awaiting a second owner"),
                            ("invitation", "Invitation with a privileged role awaiting a second owner"),
                            ("access_request", "A member asks for a role"),
                            ("ownership_transfer", "An owner hands ownership to another member"),
                        ],
                        max_length=30,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("awaiting_nominee", "Awaiting the nominee's acceptance"),
                            ("pending", "Awaiting a decision"),
                            ("approved", "Approved"),
                            ("declined", "Declined"),
                            ("canceled", "Canceled"),
                        ],
                        default="pending",
                        max_length=30,
                    ),
                ),
                ("base_version", models.PositiveIntegerField(blank=True, null=True)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("name", models.CharField(blank=True, max_length=120)),
                ("message", models.CharField(blank=True, max_length=500)),
                ("reason", models.CharField(blank=True, max_length=500)),
                ("expires_at", models.DateTimeField()),
                ("nominee_accepted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.CharField(blank=True, max_length=500)),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "membership",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="access_requests",
                        to="organizations.membership",
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="access_requests",
                        to="organizations.organization",
                    ),
                ),
                (
                    "requested_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="AccessRequestRole",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="roles",
                        to="organizations.accessrequest",
                    ),
                ),
                (
                    "role",
                    models.ForeignKey(
                        db_column="role",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="access.role",
                        to_field="code",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="InvitationRole",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "invitation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="roles",
                        to="organizations.invitation",
                    ),
                ),
                (
                    "role",
                    models.ForeignKey(
                        db_column="role",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="access.role",
                        to_field="code",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="accessrequest",
            index=models.Index(fields=["organization", "status"], name="access_request_org_status"),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind__in", ["role_change", "invitation", "access_request", "ownership_transfer"])),
                name="access_request_kind_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["awaiting_nominee", "pending", "approved", "declined", "canceled"])),
                name="access_request_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "awaiting_nominee"), _negated=True),
                    ("kind", "ownership_transfer"),
                    _connector="OR",
                ),
                name="access_request_nominee_only_for_transfer",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("kind", "invitation"), _negated=True),
                    models.Q(("email", ""), _negated=True),
                    _connector="OR",
                ),
                name="access_request_invitation_has_email",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind", "invitation"), ("membership__isnull", False), _connector="OR"),
                name="access_request_names_member",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("email", django.db.models.functions.text.Lower("email"))),
                name="access_request_email_lowercase",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["awaiting_nominee", "pending"]), ("decided_at__isnull", False), _connector="OR"
                ),
                name="access_request_decided_has_time",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["awaiting_nominee", "pending"])),
                fields=("membership", "kind"),
                name="one_open_access_request_per_member",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequest",
            constraint=models.UniqueConstraint(
                condition=models.Q(("kind", "invitation"), ("status__in", ["awaiting_nominee", "pending"])),
                fields=("organization", "email"),
                name="one_open_invitation_request_per_email",
            ),
        ),
        migrations.AddConstraint(
            model_name="accessrequestrole",
            constraint=models.UniqueConstraint(fields=("request", "role"), name="unique_access_request_role"),
        ),
        migrations.AddConstraint(
            model_name="invitationrole",
            constraint=models.UniqueConstraint(fields=("invitation", "role"), name="unique_invitation_role"),
        ),
        migrations.RunPython(invitation_roles, migrations.RunPython.noop),
    ]
