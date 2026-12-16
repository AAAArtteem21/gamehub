from django.db import models
from django.conf import settings


class GameAccount(models.Model):
    PLATFORM_CHOICES = [
        ("steam", "Steam"),
        ("faceit", "Faceit"),
        ("opendota", "OpenDota"),
        ("deadlock", "Deadlock"),
        ("lol", "League of Legends"),
        ("valorant", "Valorant"),
        ("pubg", "PUBG"),
        ("roblox", "Roblox"),
        ("manual", "Manual"),
        ("fortnite", "Fortnite"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="game_accounts"
    )
    platform = models.CharField(max_length=20, choices=PLATFORM_CHOICES)
    external_id = models.CharField(max_length=100)
    verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_synced_at = models.DateTimeField(null=True,blank=True)
    nickname = models.CharField(max_length=100, blank=True)
    avatar = models.URLField(blank=True)
    skill_rating = models.IntegerField(null=True, blank=True, help_text="ELO/MMR — если платформа его даёт")
    game_label = models.CharField(max_length=50, blank=True, help_text="Человекочитаемое название игры для лидерборда")
    extra_stats = models.JSONField(null=True, blank=True, help_text="Доп. статистика: winrate, топ герои и т.д.")

    class Meta:
        unique_together = ("platform", "external_id")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "platform"],
                name="uniq_gameaccount_user_platform",
            ),
        ]
        indexes = [
            models.Index(
                fields=["game_label", "-skill_rating"],
                name="ga_leaderboard_idx",
            ),
            models.Index(
                fields=["platform", "game_label", "-skill_rating"],
                name="ga_leaderboard_platform_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.platform}"


class DailySnapshot(models.Model):
    game_account = models.ForeignKey(
        GameAccount,
        on_delete=models.CASCADE,
        related_name="snapshots"
    )
    appid = models.IntegerField()
    game_name = models.CharField(max_length=100)
    playtime_forever = models.IntegerField(help_text="в минутах, общее время на момент снимка")
    playtime_2weeks = models.IntegerField(null=True, blank=True, help_text="минуты за последние 14 дней")
    date = models.DateField()

    class Meta:
        unique_together = ("game_account", "appid", "date")
        indexes = [
            models.Index(fields=["game_account", "date"]),
        ]
        ordering = ["-date"]

    def __str__(self):
        return f"{self.game_account} — {self.game_name} ({self.date})"

class FavoritePlayer(models.Model):
    """
    Избранное: либо user сайта (target_user), либо гость (platform + external_id).
    """
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorites_owned",
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="favorited_by",
    )
    platform = models.CharField(max_length=32, blank=True, default="")
    external_id = models.CharField(max_length=128, blank=True, default="")
    display_name = models.CharField(max_length=128, blank=True, default="")
    avatar_url = models.URLField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "target_user"],
                condition=models.Q(target_user__isnull=False),
                name="uniq_favorite_owner_user",
            ),
            models.UniqueConstraint(
                fields=["owner", "platform", "external_id"],
                condition=models.Q(external_id__gt=""),
                name="uniq_favorite_owner_external",
            ),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        if self.target_user_id:
            return f"{self.owner_id} → user:{self.target_user_id}"
        return f"{self.owner_id} → {self.platform}:{self.external_id}"

class ClanActivity(models.Model):
    KIND_CHOICES = [
        ("joined", "Joined"),
        ("match", "Match"),
        ("other", "Other"),
    ]
    clan = models.ForeignKey(
        "clans.Clan",
        on_delete=models.CASCADE,
        related_name="activities",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    kind = models.CharField(max_length=32, choices=KIND_CHOICES, default="other")
    text = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
