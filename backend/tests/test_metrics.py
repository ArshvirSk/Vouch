"""Metrics registry and Prometheus rendering."""

import os
import sys
import uuid

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services import metrics


def setup_function():
    metrics.reset()


def test_normalise_path_replaces_ids():
    raw = "/commitments/11111111-1111-4111-8111-111111111111/evidence"
    assert metrics.normalise_path(raw) == "/commitments/{id}/evidence"
    assert metrics.normalise_path("/commitments") == "/commitments"
    assert metrics.normalise_path("/") == "/"


def test_render_contains_request_and_job_counters():
    metrics.record_request("GET", f"/commitments/{uuid.uuid4()}", 200)
    metrics.record_request("GET", f"/commitments/{uuid.uuid4()}", 200)
    metrics.record_job("deadline_worker", True)
    metrics.record_job("anchor_batch", False)

    text = metrics.render()
    assert 'vouch_http_requests_total{method="GET",path="/commitments/{id}",status="200"} 2' in text
    assert 'vouch_job_runs_total{job="deadline_worker",result="success"} 1' in text
    assert 'vouch_job_runs_total{job="anchor_batch",result="failure"} 1' in text
    assert "# TYPE vouch_http_requests_total counter" in text


def test_metrics_endpoint_serves_text():
    from app.main import app

    client = TestClient(app)
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "vouch_http_requests_total" in response.text
    # The scrape itself is not counted.
    assert 'path="/metrics"' not in response.text
