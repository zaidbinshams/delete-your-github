"""FastAPI entry point: creates the app and defines its routes."""

import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.config import settings
from app.github_client import (
    GitHubClient,
    GitHubError,
    InvalidUsername,
    NotAUser,
    RateLimited,
    UserNotFound,
    parse_username,
)
from app.gemini import GeminiClient, GeminiError, GeminiQuotaReached
from app.models import ErrorResponse, RoastRequest, RoastResponse, SignalsResponse
from app.rate_limit import RateLimiter, TooManyRequests
from app.reviewer import review
from app.scoring import score_signals
from app.signals import extract_signals
from app.storage import Storage, StorageError

app = FastAPI(
    title="Delete Your GitHub API",
    description="Recruiter-style reviews of public GitHub profiles.",
    version="0.1.0",
)

# Browsers block calls between different origins unless the API allows them.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def require_proxy_secret(request: Request, call_next) -> Response:
    """Turn away requests that did not come through our own website.

    The health check stays open for Render, and so do the API docs.
    """
    expected = settings.proxy_secret.get_secret_value()
    path = request.url.path
    is_protected = path.startswith("/api/") and path != "/api/health"
    if expected and is_protected:
        given = request.headers.get("x-proxy-secret", "")
        # Takes equally long for any wrong value, so timing gives nothing away.
        if not secrets.compare_digest(given.encode(), expected.encode()):
            return _error_response(403, "forbidden", "Please use the website.")
    return await call_next(request)


# --- Errors ---

# Error class -> HTTP status and the code the frontend can check.
GITHUB_ERRORS = {
    InvalidUsername: (400, "invalid_username"),
    UserNotFound: (404, "user_not_found"),
    NotAUser: (422, "not_a_user"),
    # 503, not 429: the visitor did nothing wrong, our shared GitHub quota ran out.
    RateLimited: (503, "github_rate_limited"),
    GitHubError: (502, "github_unavailable"),
}


def _error_response(
    status: int, code: str, message: str, retry_at: datetime | None = None
) -> JSONResponse:
    headers = {}
    if retry_at:
        seconds = (retry_at - datetime.now(UTC)).total_seconds()
        headers["Retry-After"] = str(max(int(seconds), 1))
    body = ErrorResponse(code=code, message=message, retry_at=retry_at)
    return JSONResponse(body.model_dump(mode="json"), status, headers)


@app.exception_handler(GitHubError)
def handle_github_error(_: Request, error: GitHubError) -> JSONResponse:
    status, code = GITHUB_ERRORS[type(error)]
    retry_at = error.resets_at if isinstance(error, RateLimited) else None
    return _error_response(status, code, str(error), retry_at)


@app.exception_handler(GeminiError)
def handle_gemini_error(_: Request, error: GeminiError) -> JSONResponse:
    is_quota = isinstance(error, GeminiQuotaReached)
    code = "ai_quota_reached" if is_quota else "ai_unavailable"
    return _error_response(503, code, str(error))


@app.exception_handler(StorageError)
def handle_storage_error(_: Request, error: StorageError) -> JSONResponse:
    return _error_response(503, "storage_unavailable", str(error))


@app.exception_handler(TooManyRequests)
def handle_too_many_requests(_: Request, error: TooManyRequests) -> JSONResponse:
    return _error_response(429, "too_many_requests", str(error), error.retry_at)


# --- Routes ---


async def get_github_client() -> AsyncIterator[GitHubClient]:
    async with GitHubClient(settings) as client:
        yield client


async def get_gemini_client() -> AsyncIterator[GeminiClient]:
    async with GeminiClient(settings) as client:
        yield client


storage = Storage(settings)
limiter = RateLimiter(settings.new_roasts_per_hour)


def get_storage() -> Storage:
    return storage


def get_limiter() -> RateLimiter:
    return limiter


def get_visitor(request: Request) -> str:
    """The visitor's IP address.

    Behind our proxy every request comes from Cloudflare, which passes on the real
    address. That header is trusted only if the proxy secret was checked first, since
    otherwise anyone could write any address in it.
    """
    if settings.proxy_secret.get_secret_value():
        return request.headers.get("x-visitor-ip", "unknown")
    return request.client.host if request.client else "unknown"


class HealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/api/health", tags=["system"])
def health() -> HealthResponse:
    """Report that the API is running."""
    return HealthResponse(status="ok")


ERROR_RESPONSES = {
    400: {"model": ErrorResponse, "description": "Not a valid username"},
    404: {"model": ErrorResponse, "description": "No such user"},
    422: {"model": ErrorResponse, "description": "The account is an organization"},
    502: {"model": ErrorResponse, "description": "GitHub could not be reached"},
    429: {"model": ErrorResponse, "description": "Too many new roasts for one visitor"},
    503: {"model": ErrorResponse, "description": "A GitHub or AI limit was reached"},
}


@app.get("/api/signals/{username}", tags=["reviews"], responses=ERROR_RESPONSES)
async def get_signals(
    username: str,
    client: Annotated[GitHubClient, Depends(get_github_client)],
    limiter: Annotated[RateLimiter, Depends(get_limiter)],
    visitor: Annotated[str, Depends(get_visitor)],
) -> SignalsResponse:
    """Signals and scores for one user, worked out by code without any AI."""
    username = parse_username(username)
    limiter.add(visitor)
    snapshot = await client.fetch_snapshot(username)
    signals = extract_signals(snapshot)
    return SignalsResponse(signals=signals, scores=score_signals(signals))


@app.post("/api/roasts", tags=["reviews"], responses=ERROR_RESPONSES)
async def create_roast_for_user(
    request: RoastRequest,
    github: Annotated[GitHubClient, Depends(get_github_client)],
    gemini: Annotated[GeminiClient, Depends(get_gemini_client)],
    storage: Annotated[Storage, Depends(get_storage)],
    limiter: Annotated[RateLimiter, Depends(get_limiter)],
    visitor: Annotated[str, Depends(get_visitor)],
) -> RoastResponse:
    """Review one profile and save the result.

    Asking again within 24 hours returns the saved result, unless `refresh` is true.
    Every claim in the roast cites facts from the response.
    """
    try:
        return await review(
            parse_username(request.username),
            request.tone,
            request.refresh,
            github,
            gemini,
            storage,
            before_new_roast=lambda: limiter.add(visitor),
        )
    except GeminiError:
        limiter.undo(visitor)
        raise


@app.get(
    "/api/roasts/{share_id}",
    tags=["reviews"],
    responses={
        404: {"model": ErrorResponse, "description": "No such result"},
        503: {"model": ErrorResponse, "description": "The database is unavailable"},
    },
    response_model=RoastResponse,
)
async def get_roast(
    share_id: str, storage: Annotated[Storage, Depends(get_storage)]
) -> RoastResponse | JSONResponse:
    """A saved result, exactly as it was when it was written."""
    result = await storage.load(share_id)
    if result is None:
        return _error_response(404, "roast_not_found", "This result doesn't exist.")
    return result
