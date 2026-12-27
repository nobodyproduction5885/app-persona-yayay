import json
from io import StringIO
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .models import Collective, CollectiveMembership, CollectiveMembershipAudit
from .observability import record_membership_operation
from .services import InvalidRoleError, add_member, change_member_role, remove_member

User = get_user_model()


class CollectiveTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", email="testuser@example.com", password="password"
        )
        self.admin_user = User.objects.create_user(
            username="adminuser", email="adminuser@example.com", password="password"
        )
        self.collective = Collective.objects.create(
            name="Test Collective", description="Test Description"
        )
        CollectiveMembership.objects.create(
            user=self.admin_user, collective=self.collective, role="admin"
        )

    def test_collectives_list_view(self):
        self.client.login(username="testuser", password="password")
        response = self.client.get(reverse("collectives:collective_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Collective")

    def test_collective_detail_view(self):
        self.client.login(username="testuser", password="password")
        response = self.client.get(
            reverse("collectives:collective_detail", args=[self.collective.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Collective")

    def test_create_collective_view(self):
        self.client.login(username="testuser", password="password")
        response = self.client.post(
            reverse("collectives:collective_create"),
            {"name": "New Collective", "description": "New Description"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Collective.objects.filter(name="New Collective").exists())
        new_collective = Collective.objects.get(name="New Collective")
        self.assertTrue(new_collective.is_admin(self.user))

    def test_update_collective_view(self):
        self.client.login(username="adminuser", password="password")
        response = self.client.post(
            reverse("collectives:collective_update", args=[self.collective.pk]),
            {"name": "Updated Collective", "description": "Updated Description"},
        )
        self.assertEqual(response.status_code, 302)
        self.collective.refresh_from_db()
        self.assertEqual(self.collective.name, "Updated Collective")

    def test_delete_collective_view(self):
        self.client.login(username="adminuser", password="password")
        response = self.client.post(
            reverse("collectives:collective_delete", args=[self.collective.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Collective.objects.filter(pk=self.collective.pk).exists())

    def test_non_admin_cannot_update_collective(self):
        self.client.login(username="testuser", password="password")
        response = self.client.post(
            reverse("collectives:collective_update", args=[self.collective.pk]),
            {"name": "Attempted Update", "description": "Attempted Description"},
        )
        self.assertEqual(response.status_code, 403)


class CollectiveServiceTests(TestCase):
    def setUp(self):
        self.actor = User.objects.create_user(
            username="actor", email="actor@example.com", password="password"
        )
        self.member = User.objects.create_user(
            username="member", email="member@example.com", password="password"
        )
        self.collective = Collective.objects.create(
            name="Service Collective", description="Service Description"
        )

    @patch("collectives.services.record_membership_added")
    def test_add_member_creates_audit_and_emits_observability(self, record_mock):
        result = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
            role="member",
            metadata={"source": "test"},
        )

        self.assertIsNotNone(result.audit)
        self.assertEqual(CollectiveMembership.objects.count(), 1)
        self.assertEqual(CollectiveMembershipAudit.objects.count(), 1)
        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "success")
        self.assertEqual(result.audit.metadata["source"], "test")

    @patch("collectives.services.record_membership_added")
    def test_add_member_idempotent_records_noop_outcome(self, record_mock):
        add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
        )
        record_mock.reset_mock()

        result = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
        )

        self.assertIsNone(result.audit)
        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "noop")

    @patch("collectives.services.record_membership_added")
    def test_add_member_invalid_role_records_error(self, record_mock):
        with self.assertRaises(InvalidRoleError):
            add_member(
                collective=self.collective,
                member=self.member,
                actor=self.actor,
                role="invalid",
            )

        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "error")

    @patch("collectives.services.record_membership_role_changed")
    def test_change_member_role_records_old_and_new_roles(self, record_mock):
        membership = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
            role="member",
        ).membership

        result = change_member_role(
            membership=membership,
            actor=self.actor,
            new_role="moderator",
            metadata={"reason": "promotion"},
        )

        self.assertIsNotNone(result.audit)
        result.audit.refresh_from_db()
        self.assertEqual(result.audit.old_role, "member")
        self.assertEqual(result.audit.new_role, "moderator")
        record_mock.assert_called()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "success")

    @patch("collectives.services.record_membership_role_changed")
    def test_change_member_role_noop_when_role_unchanged(self, record_mock):
        membership = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
            role="member",
        ).membership

        result = change_member_role(
            membership=membership,
            actor=self.actor,
            new_role="member",
        )

        self.assertIsNone(result.audit)
        self.assertEqual(CollectiveMembershipAudit.objects.count(), 1)
        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "noop")

    @patch("collectives.services.record_membership_role_changed")
    def test_change_member_role_invalid_role_records_error(self, record_mock):
        membership = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
            role="member",
        ).membership

        with self.assertRaises(InvalidRoleError):
            change_member_role(
                membership=membership,
                actor=self.actor,
                new_role="owner",
            )

        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "error")

    @patch("collectives.services.record_membership_role_changed")
    def test_change_member_role_emits_error_on_save_failure(self, record_mock):
        membership = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
        ).membership

        with patch.object(CollectiveMembership, "save", side_effect=RuntimeError("db")):
            with self.assertRaises(RuntimeError):
                change_member_role(
                    membership=membership,
                    actor=self.actor,
                    new_role="moderator",
                )

        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "error")

    @patch("collectives.services.record_membership_removed")
    def test_remove_member_creates_audit(self, record_mock):
        membership = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
        ).membership

        result = remove_member(
            membership=membership,
            actor=self.actor,
            metadata={"reason": "voluntary"},
        )

        self.assertIsNone(result.membership)
        self.assertEqual(CollectiveMembership.objects.count(), 0)
        self.assertEqual(CollectiveMembershipAudit.objects.filter(action="removed").count(), 1)
        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "success")

    @patch("collectives.services.record_membership_removed")
    def test_remove_member_emits_error_when_delete_fails(self, record_mock):
        membership = add_member(
            collective=self.collective,
            member=self.member,
            actor=self.actor,
        ).membership

        with patch.object(CollectiveMembership, "delete", side_effect=RuntimeError("db")):
            with self.assertRaises(RuntimeError):
                remove_member(
                    membership=membership,
                    actor=self.actor,
                )

        record_mock.assert_called_once()
        self.assertEqual(record_mock.call_args.kwargs["outcome"], "error")

    def test_export_membership_audit_command_outputs_table_and_json(self):
        add_member(collective=self.collective, member=self.member, actor=self.actor)
        change_member_role(
            membership=CollectiveMembership.objects.get(
                collective=self.collective, user=self.member
            ),
            actor=self.actor,
            new_role="moderator",
        )

        stdout = StringIO()
        call_command("export_membership_audit", limit=5, stdout=stdout)
        output = stdout.getvalue()
        self.assertIn("Service Collective", output)
        self.assertIn("role_changed", output)

        with TemporaryDirectory() as tmpdir:
            output_path = f"{tmpdir}/audit.json"
            call_command(
                "export_membership_audit",
                format="json",
                limit=2,
                output=output_path,
            )
            with open(output_path) as handle:
                payload = json.load(handle)
        self.assertEqual(len(payload), 2)
        self.assertEqual(payload[0]["collective"]["name"], "Service Collective")


class _DummyMetric:
    def __init__(self):
        self.calls: list[dict[str, str]] = []
        self.inc_called = False
        self.observed: list[float] = []

    def labels(self, **labels):
        self.calls.append(labels)
        return self

    def inc(self):
        self.inc_called = True

    def observe(self, value: float):
        self.observed.append(value)


class CollectiveObservabilityTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        self.metrics_stub = type(
            "_Metrics", (),
            {
                "operations": _DummyMetric(),
                "latency": _DummyMetric(),
                "default_labels": {"service": "test"},
                "registry": object(),
            },
        )()

    @patch("collectives.observability._safe_emitter", return_value=None)
    @patch("collectives.observability._safe_tracing_state", return_value=None)
    @patch("collectives.observability._ensure_metrics")
    def test_record_membership_operation_handles_missing_ids(
        self, ensure_metrics: Mock, safe_tracing: Mock, safe_emitter: Mock
    ):
        ensure_metrics.return_value = self.metrics_stub

        record_membership_operation(
            "added",
            collective_id=1,
            member_id=None,
            actor_id=None,
            elapsed_ms=-10,
            outcome="success",
        )

        self.assertTrue(self.metrics_stub.operations.inc_called)
        self.assertEqual(
            self.metrics_stub.operations.calls[-1],
            {"operation": "added", "outcome": "success", "service": "test"},
        )
        # Latency should clamp negatives to zero.
        self.assertEqual(self.metrics_stub.latency.observed[-1], 0.0)

    @patch("collectives.observability._safe_emitter")
    @patch("collectives.observability._safe_tracing_state", return_value=None)
    @patch("collectives.observability._ensure_metrics", return_value=None)
    def test_record_membership_operation_swallows_emitter_errors(
        self, ensure_metrics: Mock, safe_tracing: Mock, safe_emitter: Mock
    ):
        failing_emitter = Mock()
        failing_emitter.emit.side_effect = RuntimeError("boom")
        safe_emitter.return_value = failing_emitter

        record_membership_operation(
            "removed",
            collective_id=7,
            member_id="invalid",
            actor_id="bad",
            elapsed_ms=5,
            outcome="error",
        )

        failing_emitter.emit.assert_called_once()
