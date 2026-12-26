"""
FlowDocs AI - Gemini AI Service

Provides controlled Gemini API communication
for technical documentation generation.

Only sanitized integration data is submitted.
"""

from dataclasses import dataclass, field
from http.client import HTTPSConnection, HTTPException
import json
import logging
import re
import ssl
import time
from typing import Any, Mapping

from app.models.documentation import (
    AIDocumentationResponse,
)

from app.parsers.models import ParsedIntegrationFlow

from app.services.ai_sanitization_service import (
    AISanitizationService,
    AISanitizationError,
    SanitizedAIInput,
)

from app.services.prompt_builder_service import (
    PromptBuilderService,
    PromptBuilderError,
)

logger = logging.getLogger(__name__)


# ==========================================
# Gemini Service Exception
# ==========================================


class GeminiServiceError(Exception):
    """Raised when Gemini documentation generation fails."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "GEMINI_SERVICE_ERROR",
    ) -> None:

        super().__init__(message)

        self.message = message

        self.code = code


# ==========================================
# Gemini Token Usage
# ==========================================


@dataclass(frozen=True, slots=True)
class GeminiTokenUsage:

    input_tokens: int | None

    output_tokens: int | None

    total_tokens: int | None


# ==========================================
# Gemini Documentation Result
# ==========================================


@dataclass(frozen=True, slots=True)
class GeminiDocumentationResult:

    documentation: AIDocumentationResponse = field(repr=False)

    sanitized_input: SanitizedAIInput = field(repr=False)

    usage: GeminiTokenUsage

    model: str


# ==========================================
# Gemini AI Service
# ==========================================


class GeminiService:
    """Generate structured technical documentation using Gemini."""

    API_HOST = "generativelanguage.googleapis.com"

    API_VERSION = "v1beta"

    MAX_HTTP_RESPONSE_BYTES = 2 * 1024 * 1024

    MAX_RETRY_DELAY_SECONDS = 10

    RETRYABLE_STATUS_CODES = frozenset(
        {
            429,
            500,
            502,
            503,
            504,
        }
    )

    # ======================================
    # Constructor
    # ======================================

    def __init__(
        self,
        config: Mapping[str, Any],
    ) -> None:

        self.enabled = config["GEMINI_ENABLED"]

        self._api_key = config["GEMINI_API_KEY"]

        self.model = config["GEMINI_MODEL"].strip()

        self.timeout_seconds = config["GEMINI_TIMEOUT_SECONDS"]

        self.max_retries = config["GEMINI_MAX_RETRIES"]

        self.max_input_tokens = config["GEMINI_MAX_INPUT_TOKENS"]

        self.max_output_tokens = config["GEMINI_MAX_OUTPUT_TOKENS"]

        self.sanitization_service = AISanitizationService()

        self.prompt_builder = PromptBuilderService()

        if self.model.startswith("models/"):

            self.model = self.model.removeprefix("models/")

        if self.enabled:

            self._validate_configuration()

        logger.info(
            "Gemini service initialized. Enabled: %s.",
            self.enabled,
        )

    # ======================================
    # Configuration Validation
    # ======================================

    def _validate_configuration(self) -> None:

        if not isinstance(self._api_key, str) or not re.fullmatch(
            r"[!-~]+",
            self._api_key,
        ):

            raise GeminiServiceError(
                "Gemini API key configuration is invalid.",
                code="INVALID_GEMINI_API_KEY",
            )

        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",
            self.model,
        ):

            raise GeminiServiceError(
                "Gemini model configuration is invalid.",
                code="INVALID_GEMINI_MODEL",
            )

        settings = {
            "timeout": (
                self.timeout_seconds,
                1,
            ),
            "maximum retries": (
                self.max_retries,
                0,
            ),
            "input token limit": (
                self.max_input_tokens,
                1,
            ),
            "output token limit": (
                self.max_output_tokens,
                1,
            ),
        }

        for name, (value, minimum) in settings.items():

            if type(value) is not int or value < minimum:

                raise GeminiServiceError(
                    f"Invalid Gemini {name} configuration.",
                    code="INVALID_GEMINI_CONFIGURATION",
                )

    # ======================================
    # Documentation Generation
    # ======================================

    def generate_documentation(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
        *,
        consent: bool = False,
    ) -> GeminiDocumentationResult:
        """
        Generate technical documentation from
        sanitized integration analysis.
        """

        if not self.enabled:

            raise GeminiServiceError(
                "Gemini AI generation is currently disabled.",
                code="GEMINI_DISABLED",
            )

        if consent is not True:

            raise GeminiServiceError(
                "Consent is required before external AI processing.",
                code="AI_CONSENT_REQUIRED",
            )

        # ======================================
        # Prepare Sanitized Integration Data
        # ======================================

        try:

            sanitized_input = self.sanitization_service.prepare(flows)

            prompt = self.prompt_builder.build_prompt(sanitized_input)

        except (
            AISanitizationError,
            PromptBuilderError,
        ) as exc:

            raise GeminiServiceError(
                "Unable to prepare integration data for AI generation.",
                code="AI_INPUT_PREPARATION_FAILED",
            ) from exc

        # ======================================
        # Prepare Gemini Request
        # ======================================

        generation_request = {
            "systemInstruction": {"parts": [{"text": prompt.system_instruction}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt.user_prompt}],
                }
            ],
            "generationConfig": {
                "candidateCount": 1,
                "maxOutputTokens": self.max_output_tokens,
                "responseMimeType": "application/json",
            },
        }

        # ======================================
        # Token Limit Verification
        # ======================================

        input_tokens = self._count_tokens(generation_request)

        if input_tokens > self.max_input_tokens:

            raise GeminiServiceError(
                "Integration analysis exceeds the configured " "AI input token limit.",
                code="GEMINI_INPUT_TOKEN_LIMIT",
            )

        logger.info(
            "AI input token verification completed. Tokens: %d.",
            input_tokens,
        )

        # ======================================
        # Generate Documentation
        # ======================================

        response = self._request(
            operation="generateContent",
            payload=generation_request,
        )

        response_text = self._extract_response_text(response)

        # ======================================
        # Validate AI Output
        # ======================================

        try:

            documentation = self.prompt_builder.validate_response(
                response_text,
                sanitized_input,
            )

        except PromptBuilderError as exc:

            raise GeminiServiceError(
                "Generated documentation failed validation.",
                code="INVALID_AI_DOCUMENTATION",
            ) from exc

        usage = self._extract_token_usage(
            response,
            input_tokens,
        )

        logger.info(
            "AI documentation generated and validated. Flows: %d.",
            len(documentation.integration_flows),
        )

        return GeminiDocumentationResult(
            documentation=documentation,
            sanitized_input=sanitized_input,
            usage=usage,
            model=self.model,
        )

    # ======================================
    # Gemini Token Counting
    # ======================================

    def _count_tokens(
        self,
        generation_request: dict[str, Any],
    ) -> int:

        response = self._request(
            operation="countTokens",
            payload={
                "generateContentRequest": {
                    "model": f"models/{self.model}",
                    **generation_request,
                }
            },
        )

        total_tokens = response.get("totalTokens")

        if type(total_tokens) is not int or total_tokens <= 0:

            raise GeminiServiceError(
                "Unable to verify Gemini input token usage.",
                code="GEMINI_TOKEN_COUNT_FAILED",
            )

        return total_tokens

    # ======================================
    # Secure API Request
    # ======================================

    def _request(
        self,
        *,
        operation: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:

        if operation not in {
            "countTokens",
            "generateContent",
        }:

            raise GeminiServiceError(
                "Unsupported Gemini API operation.",
                code="INVALID_GEMINI_OPERATION",
            )

        path = f"/{self.API_VERSION}/models/" f"{self.model}:{operation}"

        request_body = json.dumps(
            payload,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Encoding": "identity",
            "x-goog-api-key": self._api_key,
        }

        # ======================================
        # Bounded Request Attempts
        # ======================================

        for attempt in range(self.max_retries + 1):

            connection = HTTPSConnection(
                self.API_HOST,
                timeout=self.timeout_seconds,
                context=ssl.create_default_context(),
            )

            try:

                connection.request(
                    method="POST",
                    url=path,
                    body=request_body,
                    headers=headers,
                )

                response = connection.getresponse()

                status = response.status

                retry_after = response.getheader("Retry-After")

                if status == 200:

                    content = response.read(self.MAX_HTTP_RESPONSE_BYTES + 1)

                    if len(content) > self.MAX_HTTP_RESPONSE_BYTES:

                        raise GeminiServiceError(
                            "Gemini response exceeds the permitted size.",
                            code="GEMINI_RESPONSE_TOO_LARGE",
                        )

                    return self._decode_response(content)

                logger.warning(
                    "Gemini request returned HTTP status %d.",
                    status,
                )

            except GeminiServiceError:

                raise

            except TimeoutError as exc:

                raise GeminiServiceError(
                    "The Gemini request timed out.",
                    code="GEMINI_TIMEOUT",
                ) from exc

            except (
                HTTPException,
                OSError,
            ) as exc:

                raise GeminiServiceError(
                    "Unable to connect to the Gemini service.",
                    code="GEMINI_CONNECTION_ERROR",
                ) from exc

            finally:

                connection.close()

            # ======================================
            # Retry Transient HTTP Errors
            # ======================================

            if status in self.RETRYABLE_STATUS_CODES and attempt < self.max_retries:

                delay = self._calculate_retry_delay(
                    attempt,
                    retry_after,
                )

                if delay is not None:

                    time.sleep(delay)

                    continue

            self._raise_http_error(status)

        raise GeminiServiceError(
            "Gemini request attempts exhausted.",
            code="GEMINI_RETRY_LIMIT",
        )

    # ======================================
    # Retry Delay Calculation
    # ======================================

    def _calculate_retry_delay(
        self,
        attempt: int,
        retry_after: str | None,
    ) -> float | None:

        if retry_after:

            retry_after = retry_after.strip()

            if not retry_after.isascii() or not retry_after.isdigit():

                return None

            try:

                requested_delay = int(retry_after)

            except ValueError:

                return None

            if requested_delay > self.MAX_RETRY_DELAY_SECONDS:

                return None

            return float(max(1, requested_delay))

        return float(
            min(
                2 ** min(attempt, 10),
                self.MAX_RETRY_DELAY_SECONDS,
            )
        )

    # ======================================
    # HTTP Error Mapping
    # ======================================

    @staticmethod
    def _raise_http_error(status: int) -> None:

        errors = {
            400: (
                "Gemini rejected the generation request.",
                "GEMINI_INVALID_REQUEST",
            ),
            401: (
                "Gemini authentication failed.",
                "GEMINI_AUTHENTICATION_FAILED",
            ),
            403: (
                "Gemini API access is unavailable.",
                "GEMINI_ACCESS_DENIED",
            ),
            404: (
                "The configured Gemini model is unavailable.",
                "GEMINI_MODEL_NOT_FOUND",
            ),
            429: (
                "Gemini request quota or rate limit reached.",
                "GEMINI_RATE_LIMIT",
            ),
        }

        message, code = errors.get(
            status,
            (
                "Gemini service is currently unavailable.",
                "GEMINI_PROVIDER_ERROR",
            ),
        )

        raise GeminiServiceError(
            message,
            code=code,
        )

    # ======================================
    # Decode Gemini HTTP Response
    # ======================================

    @staticmethod
    def _decode_response(
        content: bytes,
    ) -> dict[str, Any]:

        try:

            response = json.loads(content.decode("utf-8"))

        except (
            UnicodeError,
            ValueError,
            RecursionError,
        ) as exc:

            raise GeminiServiceError(
                "Gemini returned an invalid API response.",
                code="INVALID_GEMINI_RESPONSE",
            ) from exc

        if not isinstance(response, dict):

            raise GeminiServiceError(
                "Unexpected Gemini response format.",
                code="INVALID_GEMINI_RESPONSE",
            )

        return response

    # ======================================
    # Extract Generated Documentation
    # ======================================

    @staticmethod
    def _extract_response_text(
        response: dict[str, Any],
    ) -> str:

        candidates = response.get("candidates")

        if not isinstance(candidates, list) or not candidates:

            raise GeminiServiceError(
                "Gemini did not return documentation.",
                code="GEMINI_EMPTY_RESPONSE",
            )

        candidate = candidates[0]

        if not isinstance(candidate, dict):

            raise GeminiServiceError(
                "Invalid Gemini response candidate.",
                code="INVALID_GEMINI_RESPONSE",
            )

        finish_reason = candidate.get("finishReason")

        if finish_reason == "MAX_TOKENS":

            raise GeminiServiceError(
                "Generated documentation exceeded the output token limit.",
                code="GEMINI_OUTPUT_TOKEN_LIMIT",
            )

        if finish_reason != "STOP":

            raise GeminiServiceError(
                "Gemini did not complete documentation generation.",
                code="GEMINI_GENERATION_INCOMPLETE",
            )

        content = candidate.get("content")

        if not isinstance(content, dict):

            raise GeminiServiceError(
                "Invalid generated documentation content.",
                code="INVALID_GEMINI_RESPONSE",
            )

        parts = content.get("parts")

        if not isinstance(parts, list):

            raise GeminiServiceError(
                "Invalid generated documentation parts.",
                code="INVALID_GEMINI_RESPONSE",
            )

        text_parts = []

        for part in parts:

            if not isinstance(part, dict):

                continue

            # Exclude model reasoning or thought parts.

            if part.get("thought") is True:

                continue

            text = part.get("text")

            if isinstance(text, str):

                text_parts.append(text)

        response_text = "".join(text_parts).strip()

        if not response_text:

            raise GeminiServiceError(
                "Gemini generated an empty documentation response.",
                code="GEMINI_EMPTY_RESPONSE",
            )

        return response_text

    # ======================================
    # Token Usage Metadata
    # ======================================

    @staticmethod
    def _extract_token_usage(
        response: dict[str, Any],
        estimated_input_tokens: int,
    ) -> GeminiTokenUsage:

        usage = response.get("usageMetadata")

        if not isinstance(usage, dict):

            usage = {}

        def valid_count(value: Any) -> int | None:

            if type(value) is int and value >= 0:

                return value

            return None

        input_tokens = valid_count(usage.get("promptTokenCount"))

        return GeminiTokenUsage(
            input_tokens=(
                input_tokens if input_tokens is not None else estimated_input_tokens
            ),
            output_tokens=valid_count(usage.get("candidatesTokenCount")),
            total_tokens=valid_count(usage.get("totalTokenCount")),
        )
