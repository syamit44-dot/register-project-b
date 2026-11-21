from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import ProfileFarm, ProfileUser


class FarmDeletionTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username='owner@example.com')
        owner = ProfileUser.objects.create(username=user, login_username='Owner')
        self.farm = ProfileFarm.objects.create(nameFarm='Delete test', user=owner)
        admin = User.objects.create(username='admin', is_staff=True, is_superuser=True)
        self.client = APIClient()
        self.client.force_authenticate(user=admin)
        self.url = f'/api/admin/farm/{self.farm.pk}'

    def test_current_version_can_delete(self):
        self.assertEqual(self.client.delete(self.url, {'date_edit': None}, format='json').status_code, 200)
        self.assertFalse(ProfileFarm.objects.filter(pk=self.farm.pk).exists())

    def test_stale_version_preserves_farm(self):
        self.farm.date_edit = timezone.now()
        self.farm.save(update_fields=['date_edit'])
        response = self.client.delete(self.url, {'date_edit': None}, format='json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'farm_edit_conflict')
        self.assertTrue(ProfileFarm.objects.filter(pk=self.farm.pk).exists())

    def test_missing_version_preserves_farm(self):
        self.assertEqual(self.client.delete(self.url, {}, format='json').status_code, 400)
        self.assertTrue(ProfileFarm.objects.filter(pk=self.farm.pk).exists())

    def test_customer_cannot_delete(self):
        self.client.force_authenticate(user=self.farm.user.username)
        self.assertEqual(self.client.delete(self.url, {'date_edit': None}, format='json').status_code, 403)

    def test_non_object_payload_is_rejected(self):
        self.assertEqual(self.client.delete(self.url, [], format='json').status_code, 400)
