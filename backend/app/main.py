"""FastAPI entry point: creates the app and defines its routes."""

from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings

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


class HealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/api/health", tags=["system"])
def health() -> HealthResponse:
    """Report that the API is running."""
    return HealthResponse(status="ok")
