from types import SimpleNamespace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Knowledge, Meaning, Will, Wisdom

DISABLED_MIGRATIONS = {
    'home': None,
    'artifacts': None,
    'collectives': None,
    'goals': None,
    'problems': None,
    'prompts': None,
    'possessions': None,
    'personas': None,
    'solutions': None,
    'social': None,
    'metrics': None,
    'content': None,
    'leveling': None,
    'transactions': None,
}


@override_settings(MIGRATION_MODULES=DISABLED_MIGRATIONS)
class CoreFlowTests(TestCase):
    def setUp(self):
        self.password = 'password123'
        self.user = get_user_model().objects.create_user(
            username='testuser',
            password=self.password,
            email='test@example.com',
        )

    def test_landing_page_healthcheck(self):
        response = self.client.get(reverse('core:landing_page'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'app/core.html')

    def test_create_will_assigns_authenticated_user(self):
        self.client.login(username=self.user.username, password=self.password)
        response = self.client.post(reverse('core:create_will'), {'description': 'Build a habit'})
        self.assertRedirects(response, reverse('core:dashboard'))
        will = Will.objects.get(description='Build a habit')
        self.assertEqual(will.user, self.user)

    def test_prevent_cross_user_meaning_access(self):
        other_user = get_user_model().objects.create_user(
            username='other', password='password456', email='other@example.com'
        )
        will = Will.objects.create(user=other_user, description='Stay focused')
        self.client.login(username=self.user.username, password=self.password)

        response = self.client.get(reverse('core:create_meaning', args=[will.id]))
        self.assertEqual(response.status_code, 404)

    def test_dashboard_metrics_scope_to_request_user(self):
        self.client.login(username=self.user.username, password=self.password)
        own_will = Will.objects.create(user=self.user, description='Practice piano')
        own_meaning = Meaning.objects.create(will=own_will, description='Express creativity')
        own_knowledge = Knowledge.objects.create(meaning=own_meaning, description='Daily scales')
        Wisdom.objects.create(knowledge=own_knowledge, description='Improved discipline')

        other_user = get_user_model().objects.create_user(
            username='third', password='password789', email='third@example.com'
        )
        other_will = Will.objects.create(user=other_user, description='Run a marathon')
        other_meaning = Meaning.objects.create(will=other_will, description='Stay healthy')
        other_knowledge = Knowledge.objects.create(meaning=other_meaning, description='Weekly long run')
        Wisdom.objects.create(knowledge=other_knowledge, description='Resilience')

        response = self.client.get(reverse('core:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['will'], 10)
        self.assertEqual(response.context['meaning'], 5)
        self.assertEqual(response.context['knowledge'], 3)
        self.assertEqual(response.context['wisdom'], 2)

    @override_settings(DEBUG=False)
    def test_custom_404_handler_renders_template(self):
        response = self.client.get('/definitely-not-real/')
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, 'errors/404.html')
        self.assertIn('/definitely-not-real/', response.content.decode())

    def test_health_endpoint_sets_cache_control_and_treats_degraded_as_success(self):
        fake_report = SimpleNamespace(to_dict=lambda: {'status': 'degraded', 'components': {}})
        with mock.patch('core.views.build_health_report', return_value=fake_report):
            response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
