import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.config import settings
from app.db.models import AsyncSessionLocal
from app.services.github import GitHubService
from app.services.email import EmailService
from app.services.scanner import ScannerService
from app.core.metrics import scanner_runs_total

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def run_scan(redis_client=None):
    """Job function invoked by the scheduler."""
    logger.info("Scheduler: starting release scan")
    scanner_runs_total.inc()
    async with AsyncSessionLocal() as session:
        github = GitHubService(redis_client=redis_client)
        email_svc = EmailService()
        scanner = ScannerService(session, github, email_svc)
        await scanner.scan_all()


def start_scheduler(redis_client=None):
    scheduler.add_job(
        run_scan,
        trigger=IntervalTrigger(minutes=settings.SCAN_INTERVAL_MINUTES),
        kwargs={"redis_client": redis_client},
        id="release_scan",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(f"Scheduler started — scanning every {settings.SCAN_INTERVAL_MINUTES} minutes")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
