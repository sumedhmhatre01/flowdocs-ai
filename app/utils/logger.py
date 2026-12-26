import logging
from flask import Flask


def configure_logging(app: Flask) -> None:
    """Configure application logging."""

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | " "%(name)s | %(message)s"
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(app.config["LOG_LEVEL"])
    app.logger.propagate = False

    app.logger.info("FlowDocs AI initialized.")
