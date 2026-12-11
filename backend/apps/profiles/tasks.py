import logging

from celery import shared_task
from django.core.cache import cache

from .models import GameAccount
from .serivces import ProfileSyncService,SyncError

logger = logging.getLogger(__name__)


@shared_task
def sync_all_game_accounts():
    for account in GameAccount.objects.all():
        try:
            ProfileSyncService(account).sync()
            cache.delete(f'game_accounts:{account.user_id}')
        except SyncError:
            logger.exception(
                "Game account sync failed for account %s", account.pk
            )
            continue
        except Exception:
            logger.exception(
                "Unexpected game account sync failure for account %s", account.pk
            )
            continue


@shared_task
def sync_single_account(account_id):
    user_id = None
    try:
        account = GameAccount.objects.get(id=account_id)
        user_id = account.user_id
        ProfileSyncService(account).sync()
        cache.set(f"sync_status:{account_id}", {"status": "done"}, timeout=300)
    except Exception as exc:
        cache.set(
            f"sync_status:{account_id}",
            {"status": "error", "detail": str(exc)},
            timeout=300,
        )
        logger.exception("Game account sync failed for account %s", account_id)
        raise
    finally:
        cache.delete(f"profile_sync_cooldown:{account_id}")
        if user_id is not None:
            cache.delete(f'game_accounts:{user_id}')