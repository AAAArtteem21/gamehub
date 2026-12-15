from rest_framework import serializers
from .models import UserProfile
import re

class UserProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username',read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            'id','username','handle','avatar_url','steam_id','display_name',
            'bio','created_at','updated_at','onboarding_step','game_preferences'
        ]
        read_only_fields = ['steam_id','avatar_url','created_at','updated_at',]

    def validate_display_name(self,value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError('Имя слишком короткое')
        return value

    def validate_bio(self,value):
        if len(value) > 300:
            raise serializers.ValidationError('Описание слишком длинное')
        return value

    def validate_handle(self, value):
        if value is None:
            return None

        value = value.strip().removeprefix('@').lower()

        if not value:
            return None

        if not re.fullmatch(r'[a-z0-9_]{3,24}', value):
            raise serializers.ValidationError(
                'Нужно от 3 до 24 символов: латинские буквы, цифры или _.'
            )

        existing = UserProfile.objects.filter(handle__iexact=value)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise serializers.ValidationError('Этот юзернейм уже занят.')

        return value
