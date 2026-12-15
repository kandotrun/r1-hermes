import json
import logging

from r1_hermes.audit import AUDIT_LOGGER_NAME, audit_log


def test_audit_preserves_valid_metrics_when_some_values_are_nonfinite(caplog):
    with caplog.at_level(logging.INFO, logger=AUDIT_LOGGER_NAME):
        audit_log(
            "info",
            "timing",
            duration_ms=float("nan"),
            samples=[3, float("inf")],
            totals={"ok": 4, "elapsed_ms": float("-inf")},
        )

    def reject_constant(value):
        raise AssertionError(f"Invalid JSON number: {value}")

    record = json.loads(caplog.records[-1].message, parse_constant=reject_constant)
    assert "duration_ms" not in record
    assert record["samples"] == [3, None]
    assert record["totals"] == {"ok": 4, "elapsed_ms": None}
