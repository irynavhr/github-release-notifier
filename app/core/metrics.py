from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi import APIRouter
from fastapi.responses import Response

router = APIRouter(tags=["metrics"])

# Metrics
subscriptions_total = Gauge("subscriptions_total", "Total active subscriptions")
notifications_sent_total = Counter("notifications_sent_total", "Total email notifications sent", ["repo"])
github_api_requests_total = Counter("github_api_requests_total", "Total GitHub API requests", ["status"])
scanner_runs_total = Counter("scanner_runs_total", "Total scanner runs")
http_requests_total = Counter("http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])
http_request_duration_seconds = Histogram("http_request_duration_seconds", "HTTP request duration", ["endpoint"])


@router.get("/metrics", include_in_schema=False)
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
