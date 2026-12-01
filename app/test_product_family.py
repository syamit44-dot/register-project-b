from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .models import AccessKey, EquipmentModel, ProfileFarm, ProfileUser


class ProductFamilyTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="avi@example.com")
        self.owner = ProfileUser.objects.create(username=self.user, product_family="avicore")
        self.controller = EquipmentModel.objects.create(category="CONTROLLER", code="TEST", name="Test")
        self.avi = EquipmentModel.objects.get(category="AVICORE", code="AVICORE")

    @patch("app.views.create_refresh_token", return_value="refresh")
    @patch("app.views.create_access_token", return_value="access")
    @patch("app.views.verify_captcha", return_value=(True, None))
    def test_shared_signin_returns_registered_family(self, *_):
        data = dict(username="AviTest", email="signup@example.com", password="Strong123456",
                    country="Thailand", accessKey=AccessKey.objects.create().key, captcha_token="test",
                    product_family="avicore", account_type="dealer")
        signup = self.client.post("/api/signup", data, format="json")
        self.assertEqual(signup.status_code, 201, signup.data)
        data.pop("product_family")
        signed_in = self.client.post("/api/signin", data, format="json")
        self.assertEqual(signed_in.status_code, 200, signed_in.data)
        self.assertEqual(signed_in.data["product_family"], "avicore")
        self.assertEqual(signed_in.data["account_type"], "dealer")

    def test_catalog_uses_authenticated_family_and_preserves_accessories(self):
        accessory = EquipmentModel.objects.create(category="SILONIC", code="TEST", name="Scale")
        self.client.force_authenticate(self.user)
        def ids():
            return {row["id"] for row in self.client.get("/api/equipment-models?product_family=standard").data}
        self.assertNotIn(self.controller.pk, ids())
        self.assertTrue({self.avi.pk, accessory.pk} <= ids())
        self.owner.product_family = "standard"
        self.owner.save()
        self.assertNotIn(self.avi.pk, ids())
        self.assertTrue({self.controller.pk, accessory.pk} <= ids())

    def test_create_and_read_farm_enforces_family(self):
        self.client.force_authenticate(self.user)
        payload = {"farm": dict(nameFarm="Test farm", companyName="Test", country="Thailand",
                                timezone="Asia/Bangkok", contact="Test", mobile="+66812345678",
                                emailFarm="farm@example.com", saleName="Seller", saleContract={"line":"test"},
                                pdpa_consent=True, numbOfHouse="1", product_family="standard"),
                   "device":[dict(modelTemp=self.controller.pk, house="1", controllerSN="TEST-1")]}
        wrong = self.client.post("/api/request/new", payload, format="json")
        self.assertEqual(wrong.status_code, 400, wrong.data)
        payload["device"][0]["modelTemp"] = self.avi.pk
        created = self.client.post("/api/request/new", payload, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        farm = ProfileFarm.objects.get(pk=created.data["farm_id"])
        self.assertEqual(farm.product_family, "avicore")
        device = farm.devices.get()
        self.assertEqual(device.controllerSN, "TEST-1")
        self.assertIsNone(device.type)
        self.assertIsNone(device.smartlinkSN)
        other = ProfileFarm.objects.create(nameFarm="Standard", user=self.owner)
        self.assertEqual(self.client.get(f"/api/get-farm/user/{other.pk}").status_code, 404)
        self.assertEqual(len(self.client.get("/api/get-farm/user").data), 1)
        self.client.force_authenticate(User.objects.create(username="admin", is_superuser=True, is_staff=True))
        self.assertEqual(len(self.client.get("/api/get-farm/admin").data), 2)
