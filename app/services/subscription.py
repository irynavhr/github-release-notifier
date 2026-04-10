import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.db.models import Subscription
from app.services.github import GitHubService, InvalidRepoFormatError, RepoNotFoundError, RateLimitError

logger = logging.getLogger(__name__)


class SubscriptionAlreadyExistsError(Exception):
    def __init__(self, email: str, repo: str):
        self.email = email
        self.repo = repo
        super().__init__(f"Subscription already exists for {email} / {repo}")


class SubscriptionNotFoundError(Exception):
    pass


class SubscriptionService:
    def __init__(self, db: AsyncSession, github: GitHubService):
        self._db = db
        self._github = github

    async def subscribe(self, email: str, repo: str) -> Subscription:
        """
        Create a new subscription.
        - Validates repo format (400 if bad)
        - Checks repo exists on GitHub (404 if not found, 429 if rate limited)
        - Creates subscription, capturing current latest release tag as last_seen_tag
        """
        # Check repo exists (raises InvalidRepoFormatError or RepoNotFoundError)
        await self._github.check_repo_exists(repo)

        # Check for duplicate
        result = await self._db.execute(
            select(Subscription).where(
                and_(Subscription.email == email, Subscription.repo == repo, Subscription.is_active == True)
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            raise SubscriptionAlreadyExistsError(email, repo)

        # Fetch latest release to set last_seen_tag (avoid notifying about old releases on first check)
        last_seen_tag = None
        try:
            release = await self._github.get_latest_release(repo)
            if release:
                last_seen_tag = release.get("tag_name")
        except Exception as e:
            logger.warning(f"Could not fetch initial release for {repo}: {e}")

        sub = Subscription(email=email, repo=repo, last_seen_tag=last_seen_tag, is_active=True)
        self._db.add(sub)
        await self._db.commit()
        await self._db.refresh(sub)
        logger.info(f"Created subscription: {email} -> {repo} (last_seen_tag={last_seen_tag})")
        return sub

    async def unsubscribe(self, email: str, repo: str) -> bool:
        """Deactivate subscription. Returns True if found and deactivated."""
        result = await self._db.execute(
            select(Subscription).where(
                and_(Subscription.email == email, Subscription.repo == repo, Subscription.is_active == True)
            )
        )
        sub = result.scalar_one_or_none()
        if not sub:
            raise SubscriptionNotFoundError(f"No active subscription for {email} / {repo}")

        sub.is_active = False
        await self._db.commit()
        logger.info(f"Unsubscribed: {email} -> {repo}")
        return True

    async def get_active_subscriptions(self) -> list[Subscription]:
        result = await self._db.execute(
            select(Subscription).where(Subscription.is_active == True)
        )
        return result.scalars().all()

    async def update_last_seen_tag(self, subscription_id: int, tag: str):
        result = await self._db.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        sub = result.scalar_one_or_none()
        if sub:
            sub.last_seen_tag = tag
            await self._db.commit()
