# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""Bounded telemetry shutdown and durable retries of unfinished batches."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from server import Gateway  # noqa: E402
from storage import Settings  # noqa: E402
from telemetry import HttpTelemetryUploadClient, UploadResponse  # noqa: E402
from telemetry.consent import CONSENT_VERSION_V2  # noqa: E402
from telemetry.runtime import (  # noqa: E402
    TELEMETRY_EXIT_UPLOAD_SECONDS,
    TelemetryRuntime,
)
from telemetry.store import TelemetryDatabase  # noqa: E402


class _FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = json.dumps(body).encode("utf-8")

    def read(self, size=-1):
        return self._body

    def close(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _SlowClient:
    """Records every attempt and answers with a valid ACK after ``delay``."""

    def __init__(self, delay: float = 0.0):
        self.delay = delay
        self.called = []
        self.timeouts = []

    def upload(self, payload):
        self.called.append(payload)
        if self.delay:
            time.sleep(self.delay)
        return UploadResponse(status_code=202, body={"ack": True, "batch_id": payload["batch_id"]})


class _BudgetAwareClient(_SlowClient):
    """Transport-style client that accepts the remaining per-batch budget."""

    def upload(self, payload, timeout=None):
        self.timeouts.append(timeout)
        return super().upload(payload)


def _seed_pending(runtime: TelemetryRuntime, count: int) -> list[str]:
    runtime.consent.grant(2, CONSENT_VERSION_V2, allow_upload=True)
    batch_ids = []
    for index in range(count):
        batch_id = f"batch_exit_fixture_{index}"
        payload = {"schema_version": 2, "batch_id": batch_id,
                   "aggregated_rows": [{"provider": "openai"}]}
        with runtime.database.connect() as connection:
            created = f"2026-01-01T00:00:{index:02d}+00:00"
            connection.execute("INSERT INTO batches VALUES (?, 'pending', ?, ?, ?)",
                               (batch_id, json.dumps(payload), created, created))
        batch_ids.append(batch_id)
    return batch_ids


class ExitBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="relay-exit-flush-")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def runtime(self):
        runtime = TelemetryRuntime(self.path, "5.0")
        self.addCleanup(runtime.stop)
        return runtime

    def test_upload_deadline_stops_before_starting_unaffordable_batches(self):
        runtime = self.runtime()
        _seed_pending(runtime, 5)
        client = _SlowClient(delay=1.0)
        runtime.uploader = client

        acknowledged = runtime.upload_pending(deadline=time.monotonic() + 2.5)

        self.assertLessEqual(acknowledged, 3)
        self.assertEqual(len(client.called), acknowledged)
        leftover = runtime.batches.list_retryable()
        self.assertTrue(leftover, "未跑完的批次必须保留待下次重试")
        for batch in leftover:
            self.assertEqual(batch["state"], "pending",
                             "退出时没轮到的批次不得停在 uploading")

    def test_exhausted_budget_never_starts_a_batch(self):
        runtime = self.runtime()
        _seed_pending(runtime, 2)
        client = _SlowClient()
        runtime.uploader = client

        self.assertEqual(runtime.upload_pending(deadline=time.monotonic() + 0.5), 0)
        self.assertEqual(client.called, [])
        self.assertEqual(len(runtime.batches.list_retryable()), 2)

    def test_remaining_budget_is_handed_to_budget_aware_transports(self):
        runtime = self.runtime()
        _seed_pending(runtime, 1)
        client = _BudgetAwareClient()
        runtime.uploader = client

        self.assertEqual(runtime.flush(timeout=6.0), 1)
        self.assertEqual(len(client.timeouts), 1)
        self.assertIsNotNone(client.timeouts[0])
        self.assertGreater(client.timeouts[0], 0)
        self.assertLessEqual(client.timeouts[0], 6.0)

    def test_legacy_uploader_without_timeout_parameter_still_works(self):
        runtime = self.runtime()
        _seed_pending(runtime, 1)
        client = _SlowClient()
        runtime.uploader = client

        self.assertEqual(runtime.flush(timeout=6.0), 1)
        self.assertEqual(len(client.called), 1)

    def test_full_queue_drains_and_rejects_requests_after_stop(self):
        with patch("telemetry.runtime.TELEMETRY_QUEUE_CAPACITY", 2):
            runtime = self.runtime()
        runtime.set_consent(True)
        entered, release = threading.Event(), threading.Event()
        processed = []

        def aggregate(**event):
            entered.set()
            release.wait(5)
            processed.append(event["model"])

        runtime.aggregator.record_request = aggregate
        try:
            for index in range(3):
                self.assertTrue(runtime.record_request(provider="custom", status=200,
                                                       elapsed_seconds=1, model=str(index)))
                if index == 0:
                    self.assertTrue(entered.wait(2))
            self.assertFalse(runtime.record_request(provider="custom", status=200, elapsed_seconds=1))
            runtime.stop(timeout=0)
            self.assertFalse(runtime.record_request(provider="custom", status=200, elapsed_seconds=1))
        finally:
            release.set()
        runtime.stop(timeout=2)
        self.assertEqual(processed, ["0", "1", "2"])
        self.assertFalse(runtime._worker.is_alive())


class ExitThreadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="relay-exit-thread-")
        self.path = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_exit_drains_local_queue_and_uploads_ready_batches(self):
        gateway = Gateway(Settings(self.path))
        runtime = gateway.telemetry
        _seed_pending(runtime, 2)
        runtime.uploader = _BudgetAwareClient()
        self.assertTrue(runtime.record_request(provider="custom", model="queued", status=200,
                                               elapsed_seconds=1, input_tokens=5))

        gateway.shutdown()
        self.assertEqual(len(runtime.uploader.called), 3)
        self.assertTrue(all(0 < value <= TELEMETRY_EXIT_UPLOAD_SECONDS
                            for value in runtime.uploader.timeouts))
        self.assertEqual(runtime.batches.list_retryable(), [])
        self.assertFalse(runtime._worker.is_alive())

    def test_stalled_upload_respects_exit_deadline_and_restarts_retryable(self):
        gateway = Gateway(Settings(self.path))
        runtime = gateway.telemetry
        first, second = _seed_pending(runtime, 2)
        release = threading.Event()
        uploads = []

        class _StalledClient:
            def upload(self, payload, timeout=None):
                uploads.append((threading.current_thread(), payload["batch_id"]))
                release.wait(5)
                return UploadResponse(failure_kind="timeout")

        runtime.uploader = _StalledClient()
        try:
            with patch("server.TELEMETRY_EXIT_UPLOAD_SECONDS", 0.9), patch(
                    "telemetry.runtime.TELEMETRY_MIN_UPLOAD_SECONDS", 0.05):
                started = time.monotonic()
                gateway.shutdown()
                self.assertLess(time.monotonic() - started, 2.0)
            self.assertEqual([batch for _, batch in uploads], [first])
            worker, _ = uploads[0]
            self.assertTrue(worker.daemon)
            self.assertEqual(runtime.batches.read(first)["state"], "uploading")
            self.assertEqual(runtime.batches.read(second)["state"], "pending")
            TelemetryDatabase(self.path)  # Next startup restores interrupted uploads.
            self.assertEqual(runtime.batches.read(first)["state"], "pending")
        finally:
            release.set()
            for worker, _ in uploads:
                worker.join(timeout=2)

    def test_shutdown_is_still_idempotent_and_silent_on_failure(self):
        gateway = Gateway(Settings(self.path), with_telemetry=False)
        calls = []

        class _Runtime:
            def stop(self, timeout):
                pass

            def flush(self, timeout):
                calls.append(1)
                raise OSError("synthetic failure")

        gateway.telemetry = _Runtime()
        gateway.shutdown()
        gateway.shutdown()
        self.assertEqual(len(calls), 1)


class TransportTimeoutTests(unittest.TestCase):
    def test_upload_accepts_a_budget_override(self):
        captured = {}

        def opener(http_request, timeout):
            captured["timeout"] = timeout
            return _FakeResponse(202, {"ack": True, "batch_id": "batch_fixture"})

        client = HttpTelemetryUploadClient("5.0", opener=opener)
        response = client.upload({"batch_id": "batch_fixture"}, timeout=3.5)

        self.assertEqual(response.status_code, 202)
        self.assertEqual(captured["timeout"], 3.5)

    def test_upload_keeps_configured_timeout_when_none_is_given(self):
        captured = {}

        def opener(http_request, timeout):
            captured["timeout"] = timeout
            return _FakeResponse(202, {"ack": True, "batch_id": "batch_fixture"})

        client = HttpTelemetryUploadClient("5.0", timeout=9.0, opener=opener)
        client.upload({"batch_id": "batch_fixture"})

        self.assertEqual(captured["timeout"], 9.0)


if __name__ == "__main__":
    unittest.main()
