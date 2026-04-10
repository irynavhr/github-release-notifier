import re
import json
import logging
from typing import Optional
import aiohttp
import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

REPO_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$")


class GitHubError(Exception):
    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class RateLimitError(GitHubError):
    def __init__(self):
        super().__init__("GitHub API rate limit exceeded. Try again later.", 429)


class RepoNotFoundError(GitHubError):
    def __init__(self, repo: str):
        super().__init__(f"Repository '{repo}' not found.", 404)


class InvalidRepoFormatError(GitHubError):
    def __init__(self):
        super().__init__("Invalid repository format. Use 'owner/repo'.", 400)


def validate_repo_format(repo: str) -> bool:
    return bool(REPO_PATTERN.match(repo))


class GitHubService:
    def __init__(self, redis_client: Optional[aioredis.Redis] = None):
        self._redis = redis_client
        self._headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if settings.GITHUB_TOKEN:
            self._headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN}"

    async def _get_cached(self, key: str) -> Optional[dict]:
        if not self._redis:
            return None
        try:
            data = await self._redis.get(key)
            if data:
                return json.loads(data)
        except Exception as e:
            logger.warning(f"Redis get error: {e}")
        return None

    async def _set_cached(self, key: str, value: dict, ttl: int = None):
        if not self._redis:
            return
        try:
            await self._redis.set(key, json.dumps(value), ex=ttl or settings.REDIS_CACHE_TTL)
        except Exception as e:
            logger.warning(f"Redis set error: {e}")

    async def check_repo_exists(self, repo: str) -> bool:
        """Check if a GitHub repository exists. Raises exceptions on errors."""
        if not validate_repo_format(repo):
            raise InvalidRepoFormatError()

        cache_key = f"repo_exists:{repo}"
        cached = await self._get_cached(cache_key)
        if cached is not None:
            return cached.get("exists", False)

        url = f"{settings.GITHUB_API_URL}/repos/{repo}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=self._headers) as resp:
                if resp.status == 200:
                    await self._set_cached(cache_key, {"exists": True})
                    return True
                elif resp.status == 404:
                    raise RepoNotFoundError(repo)
                elif resp.status == 429:
                    raise RateLimitError()
                else:
                    raise GitHubError(f"GitHub API error: {resp.status}", resp.status)

    async def get_latest_release(self, repo: str) -> Optional[dict]:
        """Fetch latest release tag for a repo. Returns None if no releases."""
        if not validate_repo_format(repo):
            raise InvalidRepoFormatError()

        cache_key = f"latest_release:{repo}"
        cached = await self._get_cached(cache_key)
        if cached is not None:
            return cached if cached.get("tag_name") else None

        url = f"{settings.GITHUB_API_URL}/repos/{repo}/releases/latest"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=self._headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    await self._set_cached(cache_key, data)
                    return data
                elif resp.status == 404:
                    # No releases yet — cache empty result briefly
                    await self._set_cached(cache_key, {}, ttl=60)
                    return None
                elif resp.status == 429:
                    raise RateLimitError()
                else:
                    raise GitHubError(f"GitHub API error: {resp.status}", resp.status)
