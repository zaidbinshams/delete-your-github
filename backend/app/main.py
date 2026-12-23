"""FastAPI entry point: creates the app and defines its routes."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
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
from app.models import ErrorResponse, SignalsResponse
from app.scoring import score_signals
from app.signals import extract_signals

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


# --- Routes ---


async def get_github_client() -> AsyncIterator[GitHubClient]:
    async with GitHubClient(settings) as client:
        yield client


class HealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/api/health", tags=["system"])
def health() -> HealthResponse:
    """Report that the API is running."""
    return HealthResponse(status="ok")


@app.get(
    "/api/signals/{username}",
    tags=["reviews"],
    responses={
        400: {"model": ErrorResponse, "description": "Not a valid username"},
        404: {"model": ErrorResponse, "description": "No such user"},
        422: {"model": ErrorResponse, "description": "The account is an organization"},
        502: {"model": ErrorResponse, "description": "GitHub could not be reached"},
        503: {"model": ErrorResponse, "description": "GitHub's limit is used up"},
    },
)
async def get_signals(
    username: str, client: Annotated[GitHubClient, Depends(get_github_client)]
) -> SignalsResponse:
    """Signals and scores for one user, worked out by code without any AI."""
    snapshot = await client.fetch_snapshot(parse_username(username))
    signals = extract_signals(snapshot)
    return SignalsResponse(signals=signals, scores=score_signals(signals))
