from rest_framework import serializers

from . import constants as C
from .models import Car, Cost, ScanLog


class ScanLogSerializer(serializers.ModelSerializer):
    stage_name = serializers.ReadOnlyField()
    stage_icon = serializers.ReadOnlyField()

    class Meta:
        model = ScanLog
        fields = ["id", "stage", "stage_name", "stage_icon", "worker_name",
                  "worker_id", "note", "photo", "created_at"]


class CostSerializer(serializers.ModelSerializer):
    type_display = serializers.CharField(source="get_type_display", read_only=True)

    class Meta:
        model = Cost
        fields = ["id", "type", "type_display", "detail", "amount",
                  "vendor", "approved_by", "created_at"]


class CarSerializer(serializers.ModelSerializer):
    # computed
    stage_name = serializers.ReadOnlyField()
    stage_icon = serializers.ReadOnlyField()
    stage_index = serializers.ReadOnlyField()
    days_in_stage = serializers.ReadOnlyField()
    t2l = serializers.ReadOnlyField()
    t2l_done = serializers.ReadOnlyField()
    flag = serializers.ReadOnlyField()
    profit_est = serializers.ReadOnlyField()
    qr_url = serializers.ReadOnlyField()
    branch_display = serializers.CharField(source="get_branch_display", read_only=True)

    class Meta:
        model = Car
        fields = [
            "code", "branch", "branch_display", "plate", "brand", "model",
            "year", "color", "km", "stage", "stage_name", "stage_icon",
            "stage_index", "stage_since", "days_in_stage", "date_in",
            "frontline_at", "t2l", "t2l_done", "flag", "cost_buy",
            "cost_recon", "price_sell", "price_final", "profit_est",
            "status", "note", "qr_url",
        ]


class CarDetailSerializer(CarSerializer):
    logs = ScanLogSerializer(many=True, read_only=True)
    costs = CostSerializer(many=True, read_only=True)

    class Meta(CarSerializer.Meta):
        fields = CarSerializer.Meta.fields + ["logs", "costs"]


class CarCreateSerializer(serializers.ModelSerializer):
    """สร้างรถใหม่ -> code gen เองใน save()"""

    class Meta:
        model = Car
        fields = ["branch", "plate", "brand", "model", "year", "color",
                  "km", "cost_buy", "price_sell", "note"]


class ScanInputSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(choices=C.STAGE_KEYS)
    worker_name = serializers.CharField(required=False, allow_blank=True, default="")
    worker_id = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")
