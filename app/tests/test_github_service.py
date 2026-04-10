import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.github import (
    GitHubService,
    validate_repo_format,
    InvalidRepoFormatError,
    RepoNotFoundError,
    RateLimitError,
    GitHubError,
)


# ── validate_repo_format ────────────────────────────────────────────────────

class TestValidateRepoFormat:
    def test_valid_simple(self):
        assert validate_repo_format("owner/repo") is True

    def test_valid_with_dots(self):
        assert validate_repo_format("golang/go") is True

    def test_valid_with_dashes(self):
        assert validate_repo_format("my-org/my-repo") is True

    def test_valid_with_underscores(self):
        assert validate_repo_format("my_org/my_repo") is True

    def test_invalid_no_slash(self):
        assert validate_repo_format("ownerrepo") is False

    def test_invalid_empty(self):
        assert validate_repo_format("") is False

    def test_invalid_only_slash(self):
        assert validate_repo_format("/") is False

    def test_invalid_spaces(self):
        assert validate_repo_format("owner repo/name") is False

    def test_invalid_multiple_slashes(self):
        assert validate_repo_format("owner/repo/extra") is False


# ── GitHubService.check_repo_exists ─────────────────────────────────────────

class TestCheckRepoExists:
    @pytest.mark.asyncio
    async def test_invalid_format_raises(self):
        svc = GitHubService()
        with pytest.raises(InvalidRepoFormatError):
            await svc.check_repo_exists("badformat")

    @pytest.mark.asyncio
    async def test_repo_found_returns_true(self):
        svc = GitHubService()
        mock_resp = AsyncMock()
        mock_resp.status = 200

        with patch("aiohttp.ClientSession") as mock_session_cls:
            mock_session = AsyncMock()
            mock_session_cls.return_value.__aenter__.return_value = mock_session
            mock_session.get.return_value.__aenter__.return_value = mock_resp
            result = await svc.check_repo_exists("golang/go")

        assert result is True

    @pytest.mark.asyncio
    async def test_repo_not_found_raises(self):
        svc = GitHubService()
        mock_resp = AsyncMock()
        mock_resp.status = 404

        with patch("aiohttp.ClientSession") as mock_session_cls:
            mock_session = AsyncMock()
            mock_session_cls.return_value.__aenter__.return_value = mock_session
            mock_session.get.return_value.__aenter__.return_value = mock_resp
            with pytest.raises(RepoNotFoundError):
                await svc.check_repo_exists("nonexistent/repo")

    @pytest.mark.asyncio
    async def test_rate_limit_raises(self):
        svc = GitHubService()
        mock_resp = AsyncMock()
        mock_resp.status = 429

        with patch("aiohttp.ClientSession") as mock_session_cls:
            mock_session = AsyncMock()
            mock_session_cls.return_value.__aenter__.return_value = mock_session
            mock_session.get.return_value.__aenter__.return_value = mock_resp
            with pytest.raises(RateLimitError):
                await svc.check_repo_exists("golang/go")

    @pytest.mark.asyncio
    async def test_uses_cache_if_available(self):
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value='{"exists": true}')
        svc = GitHubService(redis_client=mock_redis)

        # Should NOT call aiohttp at all when cache hits
        with patch("aiohttp.ClientSession") as mock_session_cls:
            result = await svc.check_repo_exists("golang/go")
            mock_session_cls.assert_not_called()

        assert result is True


# ── GitHubService.get_latest_release ────────────────────────────────────────

class TestGetLatestRelease:
    @pytest.mark.asyncio
    async def test_returns_release_data(self):
        svc = GitHubService()
        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={"tag_name": "v1.2.3", "html_url": "https://github.com/x/y/releases/tag/v1.2.3"})

        with patch("aiohttp.ClientSession") as mock_session_cls:
            mock_session = AsyncMock()
            mock_session_cls.return_value.__aenter__.return_value = mock_session
            mock_session.get.return_value.__aenter__.return_value = mock_resp
            result = await svc.get_latest_release("golang/go")

        assert result["tag_name"] == "v1.2.3"

    @pytest.mark.asyncio
    async def test_returns_none_when_no_releases(self):
        svc = GitHubService()
        mock_resp = AsyncMock()
        mock_resp.status = 404

        with patch("aiohttp.ClientSession") as mock_session_cls:
            mock_session = AsyncMock()
            mock_session_cls.return_value.__aenter__.return_value = mock_session
            mock_session.get.return_value.__aenter__.return_value = mock_resp
            result = await svc.get_latest_release("golang/go")

        assert result is None

    @pytest.mark.asyncio
    async def test_rate_limit_raises(self):
        svc = GitHubService()
        mock_resp = AsyncMock()
        mock_resp.status = 429

        with patch("aiohttp.ClientSession") as mock_session_cls:
            mock_session = AsyncMock()
            mock_session_cls.return_value.__aenter__.return_value = mock_session
            mock_session.get.return_value.__aenter__.return_value = mock_resp
            with pytest.raises(RateLimitError):
                await svc.get_latest_release("golang/go")

    @pytest.mark.asyncio
    async def test_cache_hit_skips_http(self):
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value='{"tag_name": "v2.0.0"}')
        svc = GitHubService(redis_client=mock_redis)

        with patch("aiohttp.ClientSession") as mock_session_cls:
            result = await svc.get_latest_release("golang/go")
            mock_session_cls.assert_not_called()

        assert result["tag_name"] == "v2.0.0"
