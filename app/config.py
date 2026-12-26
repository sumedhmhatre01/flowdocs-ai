import os
import re

from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

# ==========================================
# Project Base Directory
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env", override=False)


# ==========================================
# Environment Variable Helpers
# ==========================================


def get_bool(name: str, default: bool = False) -> bool:
    """Read and validate a boolean environment variable."""

    value = os.getenv(name)

    if value is None:
        return default

    value = value.strip().lower()

    if value in {"true", "1", "yes", "on"}:
        return True

    if value in {"false", "0", "no", "off"}:
        return False

    raise ValueError(f"Invalid boolean configuration: {name}")


def get_int(name: str, default: int, minimum: int = 1) -> int:
    """Read and validate an integer environment variable."""

    value = os.getenv(name, str(default))

    try:
        number = int(value)
    except ValueError as exc:
        raise ValueError(f"Invalid integer configuration: {name}") from exc

    if number < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")

    return number


# ==========================================
# Base Application Configuration
# ==========================================


class Config:
    """Common configuration for FlowDocs AI."""

    # Application Information

    APP_NAME = os.getenv("APP_NAME", "FlowDocs AI")
    APP_VERSION = os.getenv("APP_VERSION", "1.0.0")

    APP_ENV = os.getenv("APP_ENV", "development").strip().lower()

    DEBUG = False
    TESTING = False

    BASE_DIR = BASE_DIR

    # --------------------------------------
    # Application Security
    # --------------------------------------

    SECRET_KEY = os.getenv("SECRET_KEY", "").strip()

    SESSION_COOKIE_NAME = "flowdocs_session"

    SESSION_COOKIE_HTTPONLY = get_bool("SESSION_COOKIE_HTTPONLY", True)

    SESSION_COOKIE_SECURE = get_bool("SESSION_COOKIE_SECURE", False)

    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")

    WTF_CSRF_ENABLED = get_bool("WTF_CSRF_ENABLED", True)

    # --------------------------------------
    # Temporary Session Management
    # --------------------------------------

    TEMP_SESSION_EXPIRY_MINUTES = get_int("TEMP_SESSION_EXPIRY_MINUTES", 30)

    PERMANENT_SESSION_LIFETIME = timedelta(minutes=TEMP_SESSION_EXPIRY_MINUTES)

    # --------------------------------------
    # Automatic Workspace Cleanup
    # --------------------------------------

    WORKSPACE_CLEANUP_ENABLED = get_bool("WORKSPACE_CLEANUP_ENABLED", True)

    WORKSPACE_CLEANUP_INTERVAL_SECONDS = get_int(
        "WORKSPACE_CLEANUP_INTERVAL_SECONDS", 60, minimum=5
    )

    # --------------------------------------
    # ZIP Upload Configuration
    # --------------------------------------

    ALLOWED_EXTENSIONS = frozenset({"zip"})

    MAX_UPLOAD_SIZE_MB = get_int("MAX_UPLOAD_SIZE_MB", 10)

    MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024

    # Allow additional space for multipart form data.
    MAX_CONTENT_LENGTH = MAX_UPLOAD_SIZE_BYTES + 1024 * 1024

    MAX_EXTRACTED_SIZE_MB = get_int("MAX_EXTRACTED_SIZE_MB", 50)

    MAX_EXTRACTED_SIZE_BYTES = MAX_EXTRACTED_SIZE_MB * 1024 * 1024

    MAX_ARCHIVE_ENTRIES = get_int("MAX_ARCHIVE_ENTRIES", 500)

    MAX_COMPRESSION_RATIO = get_int("MAX_COMPRESSION_RATIO", 100)

    MAX_SINGLE_FILE_SIZE_MB = get_int("MAX_SINGLE_FILE_SIZE_MB", 10)

    MAX_SINGLE_FILE_SIZE_BYTES = MAX_SINGLE_FILE_SIZE_MB * 1024 * 1024

    # --------------------------------------
    # Gemini AI Configuration
    # --------------------------------------

    GEMINI_ENABLED = get_bool("GEMINI_ENABLED", False)

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip()

    GEMINI_TIMEOUT_SECONDS = get_int("GEMINI_TIMEOUT_SECONDS", 90)

    GEMINI_MAX_RETRIES = get_int("GEMINI_MAX_RETRIES", 2, minimum=0)

    GEMINI_REQUESTS_PER_HOUR = get_int("GEMINI_REQUESTS_PER_HOUR", 5)

    GEMINI_MAX_INPUT_TOKENS = get_int("GEMINI_MAX_INPUT_TOKENS", 30000)

    GEMINI_MAX_OUTPUT_TOKENS = get_int("GEMINI_MAX_OUTPUT_TOKENS", 8192)

    # Maximum number of iFlows processed in one documentation request.
    # Each iFlow is processed in its own Gemini batch.
    GEMINI_MAX_BATCHES = get_int("GEMINI_MAX_BATCHES", 10)

    # --------------------------------------
    # Rate Limiting
    # --------------------------------------

    RATE_LIMIT_ENABLED = get_bool("RATE_LIMIT_ENABLED", True)

    RATELIMIT_ENABLED = RATE_LIMIT_ENABLED

    UPLOAD_REQUESTS_PER_HOUR = get_int("UPLOAD_REQUESTS_PER_HOUR", 20)

    # --------------------------------------
    # Logging Configuration
    # --------------------------------------

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper()

    # --------------------------------------
    # Configuration Validation
    # --------------------------------------

    @classmethod
    def validate(cls) -> None:
        """Validate application configuration."""

        if not re.fullmatch(r"[0-9a-fA-F]{64}", cls.SECRET_KEY):
            raise ValueError(
                "SECRET_KEY must be a valid " "64-character hexadecimal secret."
            )

        if cls.APP_ENV not in {"development", "production", "testing"}:
            raise ValueError("Invalid application environment.")

        if cls.SESSION_COOKIE_SAMESITE not in {"Lax", "Strict", "None"}:
            raise ValueError("Invalid SESSION_COOKIE_SAMESITE.")

        if cls.SESSION_COOKIE_SAMESITE == "None" and not cls.SESSION_COOKIE_SECURE:
            raise ValueError("SameSite=None requires secure cookies.")

        if cls.MAX_SINGLE_FILE_SIZE_BYTES > cls.MAX_EXTRACTED_SIZE_BYTES:
            raise ValueError("Single file size cannot exceed " "total extracted size.")

            # Validate automatic workspace cleanup.

        if cls.WORKSPACE_CLEANUP_INTERVAL_SECONDS > 3600:

            raise ValueError(
                "Workspace cleanup interval cannot " "exceed 3600 seconds."
            )
        if type(cls.GEMINI_MAX_BATCHES) is not int or not 1 <= cls.GEMINI_MAX_BATCHES <= 500:
            raise ValueError("GEMINI_MAX_BATCHES must be between 1 and 500.")

        if cls.GEMINI_ENABLED:
            if not cls.GEMINI_API_KEY:
                raise ValueError("Gemini API key is required.")

            if not cls.GEMINI_MODEL:
                raise ValueError("Gemini model is required.")

        if cls.LOG_LEVEL not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("Invalid logging level.")


# ==========================================
# Development Configuration
# ==========================================


class DevelopmentConfig(Config):
    """Configuration for local development."""

    DEBUG = get_bool("FLASK_DEBUG", True)


# ==========================================
# Production Configuration
# ==========================================


class ProductionConfig(Config):
    """Secure configuration for Render deployment."""

    DEBUG = False
    TESTING = False

    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    WTF_CSRF_ENABLED = True

    RATE_LIMIT_ENABLED = True
    RATELIMIT_ENABLED = True

    # Always enable automatic workspace cleanup
    # in production.

    WORKSPACE_CLEANUP_ENABLED = True


# ==========================================
# Testing Configuration
# ==========================================


class TestingConfig(Config):
    """Configuration for automated internal tests."""

    TESTING = True
    DEBUG = False

    GEMINI_ENABLED = False

    # Prevent background cleanup workers from
    # interfering with automated tests.

    WORKSPACE_CLEANUP_ENABLED = False


# ==========================================
# Configuration Selection
# ==========================================

config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config() -> type[Config]:
    """Return the validated configuration class."""

    environment = Config.APP_ENV

    config_class = config_by_name.get(environment)

    if config_class is None:
        raise ValueError("Unsupported application environment.")

    config_class.validate()

    return config_class
