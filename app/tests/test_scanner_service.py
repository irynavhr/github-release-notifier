import pytest
from unittest.mock import AsyncMock, MagicMock, patch, call
from app.services.scanner import ScannerService
from app.services.github import RateLimitError
from app.db.models import Subscription


def make_sub(id=1, email="a@b.com", repo="owner/repo", last_seen_tag=None):
    sub = MagicMock(spec=Subscription)
    sub.id = id
    sub.email = email
    sub.repo = repo
    sub.last_seen_tag = last_seen_tag
    sub.is_active = True
    return sub


class TestScannerService:
    @pytest.mark.asyncio
    async def test_sends_notification_on_new_release(self):
        sub = make_sub(last_seen_tag="v1.0.0")
        db = AsyncMock()
        result = AsyncMock()
        result.scalars.return_value.all.return_value = [sub]
        db.execute.return_value = result
        db.commit = AsyncMock()

        github = AsyncMock()
        github.get_latest_release.return_value = {
            "tag_name": "v2.0.0",
            "html_url": "https://github.com/owner/repo/releases/tag/v2.0.0",
        }

        email_svc = AsyncMock()

        scanner = ScannerService(db, github, email_svc)
        await scanner.scan_all()

        email_svc.send_release_notification.assert_called_once_with(
            "a@b.com", "owner/repo", "v2.0.0",
            "https://github.com/owner/repo/releases/tag/v2.0.0",
        )
        assert sub.last_seen_tag == "v2.0.0"
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_notification_when_tag_unchanged(self):
        sub = make_sub(last_seen_tag="v1.0.0")
        db = AsyncMock()
        result = AsyncMock()
        result.scalars.return_value.all.return_value = [sub]
        db.execute.return_value = result

        github = AsyncMock()
        github.get_latest_release.return_value = {"tag_name": "v1.0.0", "html_url": "..."}

        email_svc = AsyncMock()

        scanner = ScannerService(db, github, email_svc)
        await scanner.scan_all()

        email_svc.send_release_notification.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_notification_when_no_releases(self):
        sub = make_sub(last_seen_tag=None)
        db = AsyncMock()
        result = AsyncMock()
        result.scalars.return_value.all.return_value = [sub]
        db.execute.return_value = result

        github = AsyncMock()
        github.get_latest_release.return_value = None

        email_svc = AsyncMock()

        scanner = ScannerService(db, github, email_svc)
        await scanner.scan_all()

        email_svc.send_release_notification.assert_not_called()

    @pytest.mark.asyncio
    async def test_stops_on_rate_limit(self):
        sub1 = make_sub(id=1, repo="owner/repo1", last_seen_tag="v1.0")
        sub2 = make_sub(id=2, repo="owner/repo2", last_seen_tag="v1.0")

        db = AsyncMock()
        result = AsyncMock()
        result.scalars.return_value.all.return_value = [sub1, sub2]
        db.execute.return_value = result

        github = AsyncMock()
        github.get_latest_release.side_effect = RateLimitError()

        email_svc = AsyncMock()

        scanner = ScannerService(db, github, email_svc)
        await scanner.scan_all()  # should not raise

        email_svc.send_release_notification.assert_not_called()
        # Only called once before rate limit break
        assert github.get_latest_release.call_count == 1

    @pytest.mark.asyncio
    async def test_github_api_cached_per_repo(self):
        """Two subscriptions to same repo — GitHub API called only once."""
        sub1 = make_sub(id=1, email="a@b.com", repo="owner/repo", last_seen_tag="v1.0")
        sub2 = make_sub(id=2, email="c@d.com", repo="owner/repo", last_seen_tag="v1.0")

        db = AsyncMock()
        result = AsyncMock()
        result.scalars.return_value.all.return_value = [sub1, sub2]
        db.execute.return_value = result

        github = AsyncMock()
        github.get_latest_release.return_value = {"tag_name": "v2.0.0", "html_url": "http://..."}

        email_svc = AsyncMock()

        scanner = ScannerService(db, github, email_svc)
        await scanner.scan_all()

        # Called once despite two subscriptions to same repo
        assert github.get_latest_release.call_count == 1
        # Both subscribers notified
        assert email_svc.send_release_notification.call_count == 2

    @pytest.mark.asyncio
    async def test_does_not_update_tag_if_email_fails(self):
        sub = make_sub(last_seen_tag="v1.0.0")
        original_tag = sub.last_seen_tag

        db = AsyncMock()
        result = AsyncMock()
        result.scalars.return_value.all.return_value = [sub]
        db.execute.return_value = result

        github = AsyncMock()
        github.get_latest_release.return_value = {"tag_name": "v2.0.0", "html_url": "..."}

        email_svc = AsyncMock()
        email_svc.send_release_notification.side_effect = Exception("SMTP error")

        scanner = ScannerService(db, github, email_svc)
        await scanner.scan_all()

        assert sub.last_seen_tag == original_tag
        db.commit.assert_not_called()
