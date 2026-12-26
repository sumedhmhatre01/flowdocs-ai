from flask import Flask
from werkzeug.exceptions import HTTPException


def register_error_handlers(app: Flask) -> None:
    """Register centralized application error handlers."""

    @app.errorhandler(400)
    def bad_request(error):
        app.logger.warning("Invalid request received.")
        return "400 - Invalid request.", 400

    @app.errorhandler(403)
    def forbidden(error):
        app.logger.warning("Access denied.")
        return "403 - Access denied.", 403

    @app.errorhandler(404)
    def page_not_found(error):
        return "404 - Page not found.", 404

    @app.errorhandler(413)
    def file_too_large(error):
        app.logger.warning("Upload size limit exceeded.")
        return "413 - Uploaded file is too large.", 413

    @app.errorhandler(429)
    def rate_limit_exceeded(error):
        app.logger.warning("Request limit exceeded.")

        response = error.get_response()
        response.set_data("429 - Too many requests. Please try again later.")
        response.content_type = "text/plain; charset=utf-8"

        return response

    @app.errorhandler(500)
    def internal_server_error(error):
        app.logger.error("Internal server error.")
        return "500 - Internal server error.", 500

    @app.errorhandler(Exception)
    def unexpected_error(error):

        if isinstance(error, HTTPException):
            return error

        app.logger.error("Unexpected application error: %s", type(error).__name__)

        return "500 - Something went wrong.", 500
