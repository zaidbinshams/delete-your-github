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
from app.facts import build_facts
from app.gemini import GeminiClient, GeminiError, GeminiQuotaReached
from app.models import ErrorResponse, RoastRequest, RoastResponse, SignalsResponse
from app.roaster import create_roast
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
            body = ErrorResponse(code="forbidden", message="Please use the website.")
            return JSONResponse(body.model_dump(mode="json"), 403)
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


@app.exception_handler(GitHubError)
def handle_github_error(_: Request, error: GitHubError) -> JSONResponse:
    status, code = GITHUB_ERRORS[type(error)]
    retry_at = error.resets_at if isinstance(error, RateLimited) else None
    headers = {}
    if retry_at:
        seconds = (retry_at - datetime.now(UTC)).total_seconds()
        headers["Retry-After"] = str(max(int(seconds), 1))
    body = ErrorResponse(code=code, message=str(error), retry_at=retry_at)
    return JSONResponse(body.model_dump(mode="json"), status, headers)


@app.exception_handler(GeminiError)
def handle_gemini_error(_: Request, error: GeminiError) -> JSONResponse:
    is_quota = isinstance(error, GeminiQuotaReached)
    code = "ai_quota_reached" if is_quota else "ai_unavailable"
    body = ErrorResponse(code=code, message=str(error))
    return JSONResponse(body.model_dump(mode="json"), 503)


@app.exception_handler(StorageError)
def handle_storage_error(_: Request, error: StorageError) -> JSONResponse:
    body = ErrorResponse(code="storage_unavailable", message=str(error))
    return JSONResponse(body.model_dump(mode="json"), 503)


# --- Routes ---


async def get_github_client() -> AsyncIterator[GitHubClient]:
    async with GitHubClient(settings) as client:
        yield client


async def get_gemini_client() -> AsyncIterator[GeminiClient]:
    async with GeminiClient(settings) as client:
        yield client


storage = Storage(settings)


def get_storage() -> Storage:
    return storage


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
    503: {"model": ErrorResponse, "description": "A GitHub or AI limit was reached"},
}


@app.get("/api/signals/{username}", tags=["reviews"], responses=ERROR_RESPONSES)
async def get_signals(
    username: str, client: Annotated[GitHubClient, Depends(get_github_client)]
) -> SignalsResponse:
    """Signals and scores for one user, worked out by code without any AI."""
    snapshot = await client.fetch_snapshot(parse_username(username))
    signals = extract_signals(snapshot)
    return SignalsResponse(signals=signals, scores=score_signals(signals))


@app.post("/api/roasts", tags=["reviews"], responses=ERROR_RESPONSES)
async def create_roast_for_user(
    request: RoastRequest,
    github: Annotated[GitHubClient, Depends(get_github_client)],
    gemini: Annotated[GeminiClient, Depends(get_gemini_client)],
    storage: Annotated[Storage, Depends(get_storage)],
) -> RoastResponse:
    """Review one profile and save the result.

    Every claim in the roast cites facts from the response.
    """
    snapshot = await github.fetch_snapshot(parse_username(request.username))
    signals = extract_signals(snapshot)
    scores = score_signals(signals)
    facts = build_facts(signals, scores)
    roast, model = await create_roast(facts, request.tone, gemini)
    result = RoastResponse(
        tone=request.tone,
        signals=signals,
        scores=scores,
        facts=facts,
        roast=roast,
        model=model,
        created_at=datetime.now(UTC),
    )
    try:
        result.share_id = await storage.save(result)
    except StorageError:
        pass  # Already logged. A roast without a link is better than no roast.
    return result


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
        body = ErrorResponse(code="roast_not_found", message="This result doesn't exist.")
        return JSONResponse(body.model_dump(mode="json"), 404)
    return result
