from django.db import migrations, models
from django.db.models import Count


def reject_duplicate_user_platform_accounts(apps, schema_editor):
    GameAccount = apps.get_model("profiles", "GameAccount")
    duplicates = list(
        GameAccount.objects.values("user_id", "platform")
        .annotate(account_count=Count("id"))
        .filter(account_count__gt=1)[:10]
    )
    if duplicates:
        raise RuntimeError(
            "Cannot add the per-user platform account limit while duplicates "
            f"exist. Resolve these groups first: {duplicates}"
        )


class Migration(migrations.Migration):

    dependencies = [
        ("profiles", "0013_dailysnapshot_playtime_2weeks"),
    ]

    operations = [
        migrations.RunPython(
            reject_duplicate_user_platform_accounts,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name="gameaccount",
            constraint=models.UniqueConstraint(
                fields=("user", "platform"),
                name="uniq_gameaccount_user_platform",
            ),
        ),
    ]
