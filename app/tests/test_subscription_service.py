import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.subscription import (
    SubscriptionService,
    SubscriptionAlreadyExistsError,
    SubscriptionNotFoundError,
)
from app.services.github import (
    GitHubService,
    InvalidRepoFormatError,
    RepoNotFoundError,
    RateLimitError,
)
from app.db.models import Subscription


def make_mock_db(existing_sub=None):
    db = AsyncMock()
    result = AsyncMock()
    result.scalar_one_or_none.return_value = existing_sub
    db.execute.return_value = result
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    return db


def make_mock_github(exists=True, latest_release=None, raise_exc=None):
    github = AsyncMock(spec=GitHubService)
    if raise_exc:
        github.check_repo_exists.side_effect = raise_exc
    else:
        github.check_repo_exists.return_value = exists
    github.get_latest_release.return_value = latest_release
    return github


class TestSubscribe:
    @pytest.mark.asyncio
    async def test_creates_subscription_successfully(self):
        db = make_mock_db(existing_sub=None)
        github = make_mock_github(exists=True, latest_release={"tag_name": "v1.0.0"})

        svc = SubscriptionService(db, github)
        sub = await svc.subscribe("user@example.com", "golang/go")

        db.add.assert_called_once()
        db.commit.assert_called_once()
        github.check_repo_exists.assert_called_once_with("golang/go")

    @pytest.mark.asyncio
    async def test_sets_last_seen_tag_on_create(self):
        db = make_mock_db(existing_sub=None)
        github = make_mock_github(exists=True, latest_release={"tag_name": "v3.1.4"})

        # Capture the Subscription object passed to db.add
        captured = {}
        def capture_add(obj):
            captured["sub"] = obj
        db.add.side_effect = capture_add

        svc = SubscriptionService(db, github)
        await svc.subscribe("user@example.com", "golang/go")

        assert captured["sub"].last_seen_tag == "v3.1.4"

    @pytest.mark.asyncio
    async def test_sets_null_last_seen_tag_when_no_releases(self):
        db = make_mock_db(existing_sub=None)
        github = make_mock_github(exists=True, latest_release=None)

        captured = {}
        db.add.side_effect = lambda obj: captured.update({"sub": obj})

        svc = SubscriptionService(db, github)
        await svc.subscribe("user@example.com", "newrepo/norepo")

        assert captured["sub"].last_seen_tag is None

    @pytest.mark.asyncio
    async def test_raises_on_invalid_repo_format(self):
        db = make_mock_db()
        github = make_mock_github(raise_exc=InvalidRepoFormatError())

        svc = SubscriptionService(db, github)
        with pytest.raises(InvalidRepoFormatError):
            await svc.subscribe("user@example.com", "badrepo")

    @pytest.mark.asyncio
    async def test_raises_on_repo_not_found(self):
        db = make_mock_db()
        github = make_mock_github(raise_exc=RepoNotFoundError("ghost/repo"))

        svc = SubscriptionService(db, github)
        with pytest.raises(RepoNotFoundError):
            await svc.subscribe("user@example.com", "ghost/repo")

    @pytest.mark.asyncio
    async def test_raises_on_rate_limit(self):
        db = make_mock_db()
        github = make_mock_github(raise_exc=RateLimitError())

        svc = SubscriptionService(db, github)
        with pytest.raises(RateLimitError):
            await svc.subscribe("user@example.com", "golang/go")

    @pytest.mark.asyncio
    async def test_raises_on_duplicate_subscription(self):
        existing = MagicMock(spec=Subscription)
        db = make_mock_db(existing_sub=existing)
        github = make_mock_github(exists=True)

        svc = SubscriptionService(db, github)
        with pytest.raises(SubscriptionAlreadyExistsError):
            await svc.subscribe("user@example.com", "golang/go")


class TestUnsubscribe:
    @pytest.mark.asyncio
    async def test_unsubscribes_successfully(self):
        existing = MagicMock(spec=Subscription)
        existing.is_active = True
        db = make_mock_db(existing_sub=existing)
        github = make_mock_github()

        svc = SubscriptionService(db, github)
        result = await svc.unsubscribe("user@example.com", "golang/go")

        assert result is True
        assert existing.is_active is False
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_raises_when_subscription_not_found(self):
        db = make_mock_db(existing_sub=None)
        github = make_mock_github()

        svc = SubscriptionService(db, github)
        with pytest.raises(SubscriptionNotFoundError):
            await svc.unsubscribe("user@example.com", "golang/go")
