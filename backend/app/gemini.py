"""Asks Gemini for a roast, moving on to the next model when one is unavailable."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import Settings
from app.models import Roast

logger = logging.getLogger(__name__)

# Free models are often busy for a moment, so try them all a second time,
# unless the visitor has already waited too long.
PAUSE_SECONDS = 3
NO_SECOND_TRY_AFTER = 40


class GeminiError(Exception):
    """No Gemini model gave a usable answer."""


class GeminiQuotaReached(GeminiError):
    """Every model refused because the free quota is used up."""


class ModelUnavailable(Exception):
    """One model failed. `status` is the HTTP status, or None for a timeout."""

    def __init__(self, status: int | None = None):
        super().__init__(f"status {status}" if status else "timeout or no connection")
        self.status = status


# Sends one request: (model, system prompt, prompt) -> the answer as JSON text.
Send = Callable[[str, str, str], Awaitable[str]]


class GeminiClient:
    """Use as `async with GeminiClient(settings) as client`."""

    def __init__(self, settings: Settings, send: Send | None = None):
        self._models = settings.gemini_models
        self._timeout = settings.gemini_timeout_seconds
        self._send = send or self._send_to_google
        self._google: genai.Client | None = None
        key = settings.gemini_api_key.get_secret_value()
        if key:
            self._google = genai.Client(
                api_key=key,
                # The SDK would repeat failed calls to the same busy model, which
                # is slow and burns quota. We move on to the next model instead.
                http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(attempts=1)
                ),
            )

    async def __aenter__(self) -> "GeminiClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._google:
            await self._google.aio.aclose()

    async def write_roast(
        self,
        system_prompt: str,
        prompt: str,
        first_model: str | None = None,
        rounds: int = 2,
    ) -> tuple[Roast, str]:
        """Return the roast and the model that wrote it.

        `first_model` is tried before the others, for a follow-up request.
        `rounds` is how often to go through the list of models.
        """
        models = list(self._models)
        if first_model:
            models = [first_model] + [m for m in models if m != first_model]

        started = time.monotonic()
        for round_number in range(rounds):
            if round_number > 0:
                if not models or time.monotonic() - started > NO_SECOND_TRY_AFTER:
                    break
                await asyncio.sleep(PAUSE_SECONDS)
            for model in list(models):
                try:
                    answer = await self._send(model, system_prompt, prompt)
                    return Roast.model_validate_json(answer), model
                except ValidationError:
                    logger.warning("%s gave an answer in the wrong format", model)
                except ModelUnavailable as error:
                    logger.warning("%s failed: %s", model, error)
                    if error.status == 429:
                        models.remove(model)  # Out of quota, so no use asking again

        if not models:
            raise GeminiQuotaReached("Today's free AI quota is used up.")
        raise GeminiError("The AI service is busy. Try again in a minute.")

    async def _send_to_google(self, model: str, system_prompt: str, prompt: str) -> str:
        if self._google is None:
            logger.error("GEMINI_API_KEY is not set.")
            raise GeminiError("The AI service is not set up.")
        try:
            interaction = await self._google.aio.interactions.create(
                model=model,
                system_instruction=system_prompt,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": Roast.model_json_schema(),
                },
                generation_config={"thinking_level": "minimal"},
                store=False,  # Don't keep the conversation on Google's servers
                timeout=self._timeout,
            )
        except Exception as error:
            # The SDK has many error types; for us they all mean "try the next model".
            raise ModelUnavailable(getattr(error, "status_code", None)) from error
        return interaction.output_text or ""
