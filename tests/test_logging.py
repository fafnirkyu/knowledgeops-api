import json
import logging

import structlog

from app.core.logging import configure_logging


def test_configure_logging_structures_application_and_standard_logs(
    capsys,
):
    root_logger = logging.getLogger()
    previous_handlers = list(root_logger.handlers)
    previous_level = root_logger.level

    try:
        configure_logging()

        structlog.get_logger("structured_test").info(
            "structured_event",
            value=42,
        )

        logging.getLogger("standard_test").warning(
            "standard_event",
        )

        output_lines = (
            capsys.readouterr()
            .out.strip()
            .splitlines()
        )

        structured_record = json.loads(output_lines[0])
        standard_record = json.loads(output_lines[1])

        assert structured_record["event"] == "structured_event"
        assert structured_record["value"] == 42
        assert structured_record["logger"] == "structured_test"
        assert structured_record["level"] == "info"
        assert "timestamp" in structured_record

        assert standard_record["event"] == "standard_event"
        assert standard_record["logger"] == "standard_test"
        assert standard_record["level"] == "warning"
        assert "timestamp" in standard_record
    finally:
        root_logger.handlers.clear()
        root_logger.handlers.extend(previous_handlers)
        root_logger.setLevel(previous_level)
        structlog.reset_defaults()