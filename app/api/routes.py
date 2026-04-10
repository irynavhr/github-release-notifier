from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import SubscribeRequest, UnsubscribeRequest, SubscriptionResponse, MessageResponse
from app.api.auth import verify_api_key
from app.db.models import get_db
from app.services.github import GitHubService, InvalidRepoFormatError, RepoNotFoundError, RateLimitError
from app.services.subscription import SubscriptionService, SubscriptionAlreadyExistsError, SubscriptionNotFoundError
from app.core.dependencies import get_github_service

router = APIRouter(prefix="/api", tags=["subscriptions"])


@router.post(
    "/subscribe",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Subscribe to GitHub repository releases",
    dependencies=[Depends(verify_api_key)],
)
async def subscribe(
    body: SubscribeRequest,
    db: AsyncSession = Depends(get_db),
    github: GitHubService = Depends(get_github_service),
):
    """Subscribe an email address to release notifications for a GitHub repository."""
    svc = SubscriptionService(db, github)
    try:
        sub = await svc.subscribe(body.email, body.repo)
        return sub
    except InvalidRepoFormatError as e:
        raise HTTPException(status_code=400, detail=e.message)
    except RepoNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
    except RateLimitError as e:
        raise HTTPException(status_code=429, detail=e.message)
    except SubscriptionAlreadyExistsError:
        raise HTTPException(status_code=409, detail="Subscription already exists.")


@router.delete(
    "/unsubscribe",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Unsubscribe from GitHub repository releases",
    dependencies=[Depends(verify_api_key)],
)
async def unsubscribe(
    body: UnsubscribeRequest,
    db: AsyncSession = Depends(get_db),
    github: GitHubService = Depends(get_github_service),
):
    """Unsubscribe an email address from release notifications for a GitHub repository."""
    svc = SubscriptionService(db, github)
    try:
        await svc.unsubscribe(body.email, body.repo)
        return {"message": "Successfully unsubscribed."}
    except SubscriptionNotFoundError:
        raise HTTPException(status_code=404, detail="Subscription not found.")
