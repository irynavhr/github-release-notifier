import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.models import Subscription
from app.services.github import GitHubService, RateLimitError
from app.services.email import EmailService

logger = logging.getLogger(__name__)


class ScannerService:
    """
    Periodically scans all active subscriptions for new GitHub releases.
    When a new release is detected (tag differs from last_seen_tag),
    sends an email notification and updates last_seen_tag.
    """

    def __init__(self, db: AsyncSession, github: GitHubService, email_service: EmailService):
        self._db = db
        self._github = github
        self._email = email_service

    async def scan_all(self):
        """Main scan loop: check all active subscriptions for new releases."""
        result = await self._db.execute(
            select(Subscription).where(Subscription.is_active == True)
        )
        subscriptions = result.scalars().all()
        logger.info(f"Scanner: checking {len(subscriptions)} active subscriptions")

        # Group by repo to avoid redundant GitHub API calls
        repos_checked: dict[str, dict | None] = {}

        for sub in subscriptions:
            repo = sub.repo
            if repo not in repos_checked:
                try:
                    release = await self._github.get_latest_release(repo)
                    repos_checked[repo] = release
                except RateLimitError:
                    logger.warning(f"Rate limit hit while checking {repo}, skipping remaining.")
                    break
                except Exception as e:
                    logger.error(f"Error fetching release for {repo}: {e}")
                    repos_checked[repo] = None
                    continue

            release = repos_checked[repo]
            if release is None:
                continue

            new_tag = release.get("tag_name")
            if not new_tag:
                continue

            if sub.last_seen_tag == new_tag:
                continue  # Nothing new

            logger.info(f"New release detected: {repo}@{new_tag} (was: {sub.last_seen_tag}) -> notifying {sub.email}")

            try:
                release_url = release.get("html_url", f"https://github.com/{repo}/releases/tag/{new_tag}")
                await self._email.send_release_notification(sub.email, repo, new_tag, release_url)
            except Exception as e:
                logger.error(f"Failed to notify {sub.email} about {repo}@{new_tag}: {e}")
                continue  # Don't update last_seen_tag if email failed

            # Update last_seen_tag
            sub.last_seen_tag = new_tag
            await self._db.commit()

        logger.info("Scanner: scan complete")
