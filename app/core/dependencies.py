from typing import Optional
import redis.asyncio as aioredis
from fastapi import Request

from app.services.github import GitHubService


def get_github_service(request: Request) -> GitHubService:
    """Dependency that provides a GitHubService with optional Redis caching."""
    redis_client: Optional[aioredis.Redis] = getattr(request.app.state, "redis", None)
    return GitHubService(redis_client=redis_client)
