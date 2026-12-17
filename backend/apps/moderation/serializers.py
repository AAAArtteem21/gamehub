from .models import Report
from rest_framework import serializers


class ReportCreateSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(
        choices=Report.TargetType.choices,
        error_messages={"invalid_choice": "Некорректный тип цели"},
    )
    target_id = serializers.IntegerField(
        min_value=1,
        error_messages={
            "invalid": "Некорректный ID цели",
            "min_value": "Некорректный ID цели",
        },
    )
    reason = serializers.ChoiceField(
        choices=Report.Reason.choices,
        error_messages={"invalid_choice": "Некорректная причина жалобы"},
    )
    details = serializers.CharField(
        max_length=1000,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        error_messages={"max_length": "Описание слишком длинное (максимум 1000 символов)"},
    )

    def validate_details(self, value):
        value = (value or "").strip()
        if "\x00" in value:
            raise serializers.ValidationError("Некорректные символы в описании")
        return value

    def validate(self, attrs):
        if attrs["reason"] == Report.Reason.OTHER:
            if len(attrs.get("details") or "") < 10:
                raise serializers.ValidationError(
                    {
                        "details": (
                            "Для причины «Другое» опиши ситуацию подробнее "
                            "(минимум 10 символов)"
                        )
                    }
                )
        return attrs


class ReportSerializer(serializers.ModelSerializer):
    target_id = serializers.SerializerMethodField()
    target_type_label = serializers.SerializerMethodField()
    reason_label = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            "id",
            "target_type",
            "target_type_label",
            "target_id",
            "target_label",
            "reason",
            "reason_label",
            "details",
            "status",
            "status_label",
            "created_at",
            "reviewed_at",
        ]

    def get_target_id(self, obj):
        if obj.target_type == Report.TargetType.USER:
            return obj.target_user_id
        return obj.target_clan_id

    def get_target_type_label(self, obj):
        return obj.get_target_type_display()

    def get_reason_label(self, obj):
        return obj.get_reason_display()

    def get_status_label(self, obj):
        return obj.get_status_display()
