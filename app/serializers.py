import re

from rest_framework import serializers
from .models import *
from .farm_function import (
    RequestFarmFail,
    clean_sale_contract,
    validate_house_count,
    validate_timezone_value,
    validate_phone_number,
    validate_username_format,
)


def _run_validator(func, *args):
    """farm_function helpers raise RequestFarmFail; convert to DRF ValidationError."""
    try:
        return func(*args)
    except RequestFarmFail as e:
        raise serializers.ValidationError(e.detail.get("detail"))


class ProfileFarmSerializer(serializers.ModelSerializer):
    # owner info (read-only) for admin views
    user = serializers.SerializerMethodField()
    timezone = serializers.CharField(max_length=50, required=False)
    saleContract = serializers.JSONField(required=False, allow_null=True)

    class Meta:
        model = ProfileFarm
        exclude = ['ip_address', 'ip_manage']
        read_only_fields = ['id', 'date_created', 'date_edit', 'status', 'product_family', 'icon_id', 'icon_text']
        extra_kwargs = {
            'country': {'error_messages': {'invalid_choice': 'Invalid country "{input}".'}},
        }

    def get_user(self, obj):
        owner = obj.user
        auth_user = owner.username
        return {
            "id": owner.id,
            **ProfileUser.account_identity(auth_user, owner),
            "first_name": owner.first_name,
            "last_name": owner.last_name,
            "mobile": owner.mobile,
        }

    def validate(self, attrs):
        required_fields = (
            "nameFarm", "companyName", "country", "timezone", "contact", "mobile", "emailFarm", "saleName",
        )
        errors = {}
        for field in required_fields:
            if (self.instance is None or field in attrs) and not attrs.get(field):
                # Older registrations can be updated without resubmitting an unchanged blank field.
                if self.instance is None or getattr(self.instance, field) != attrs.get(field):
                    errors[field] = ["This field is required."]
        phone = attrs.get("mobile")
        if phone and (self.instance is None or phone != self.instance.mobile):
            try:
                _run_validator(validate_phone_number, phone)
            except serializers.ValidationError as error:
                errors["mobile"] = error.detail
        if self.instance is None or "saleContract" in attrs:
            contact = attrs.get("saleContract") or {}
            if not any(contact.get(field) for field in ("phone", "line", "email", "other_value")):
                if self.instance is None or (self.instance.saleContract or {}) != contact:
                    errors["saleContract"] = ["Enter at least one seller or distributor contact method."]
        if self.instance is None and attrs.get("pdpa_consent") is not True:
            errors["pdpa_consent"] = ["Consent is required to register a farm."]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def validate_numbOfHouse(self, value):
        return str(_run_validator(validate_house_count, value))

    def validate_timezone(self, value):
        return _run_validator(validate_timezone_value, value)

    def validate_saleContract(self, value):
        existing_phone = (self.instance.saleContract or {}).get("phone") if self.instance else None
        return _run_validator(clean_sale_contract, value, existing_phone)


class ProfileDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileDevice
        exclude = ['nameFarm']
        read_only_fields = ['id']

    def validate(self, attrs):
        # SMARTLINK ต้องมี smartlinkSN, TEMPVIEW ต้องไม่มี (EquipmentCategoryGuardMixin
        # เช็คเฉพาะ category ของ modelTemp ไม่ได้เช็ค field คู่นี้)
        device_type = attrs.get('type', getattr(self.instance, 'type', None))
        smartlink_sn = attrs.get('smartlinkSN', getattr(self.instance, 'smartlinkSN', None))
        if device_type == TypeChoices.SMARTLINK and not smartlink_sn:
            raise serializers.ValidationError({"smartlinkSN": "This field is required when type=SMARTLINK"})
        if device_type == TypeChoices.TEMPVIEW and smartlink_sn:
            raise serializers.ValidationError({"smartlinkSN": "This field must be empty when type=TEMPVIEW"})
        return attrs


class ProfileAlarmSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileAlarm
        exclude = ['nameFarm']
        read_only_fields = ['id']


class ProfileSilonicSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileSilonic
        exclude = ['nameFarm']
        read_only_fields = ['id']


class ProfileEggSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileEgg
        exclude = ['nameFarm']
        read_only_fields = ['id']


class ProfileUserAppSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileUserApp
        exclude = ['nameFarm']
        read_only_fields = ['id']

    def validate_username(self, value):
        username = value.strip()
        if self.instance is not None and self.instance.username == username:
            return username
        return _run_validator(validate_username_format, username)

    def validate_deviceModel(self, value):
        if value.category not in ProfileUserApp.APP_EQUIPMENT_CATEGORIES:
            raise serializers.ValidationError("Choose a controller or Weight Scale model.")
        return value


class ProfileUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileUser
        exclude = ['id']


class EquipmentModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = EquipmentModel
        fields = ['id', 'category', 'code', 'name']
        read_only_fields = fields
