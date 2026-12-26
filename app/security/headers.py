from flask import Flask, Response


def register_security_headers(app: Flask) -> None:
    """Register HTTP security headers."""

    @app.after_request
    def add_security_headers(response: Response) -> Response:

        response.headers["X-Content-Type-Options"] = "nosniff"

        response.headers["X-Frame-Options"] = "DENY"

        # Allow same-origin referrer information for
        # Flask-WTF HTTPS CSRF validation.
        # Prevent referrer sharing with external websites.

        response.headers["Referrer-Policy"] = "same-origin"

        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=()"
        )

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none';"
        )

        response.headers["Cache-Control"] = "no-store"

        if app.config["APP_ENV"] == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"

        return response
