"""Contract checks for the recorded API shapes used by the Playwright mocks.

If a response model changes, this test fails and the frontend fixture must be
re-recorded. Untyped router payloads (bridging/history/area) get an explicit
key check because the routers build plain dicts.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.routers.jury_pool import JuryPoolResponse
from app.routers.notifications import NotificationResponse
from app.schemas import (
    CommitmentListResponse,
    CommitmentResponse,
    EvidenceResponse,
    VoteResponse,
)

FIXTURES = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "e2e"
        / "fixtures"
        / "api-responses.json"
    ).read_text(encoding="utf-8")
)

COMMITMENT_ID = "11111111-1111-4111-8111-111111111111"
BASE = f"/commitments/{COMMITMENT_ID}"


@pytest.mark.parametrize(
    ("path", "model"),
    [
        ("/commitments", CommitmentListResponse),
        (BASE, CommitmentResponse),
        (f"{BASE}/jury-pool", JuryPoolResponse),
    ],
)
def test_recorded_object_shape_matches_response_model(path: str, model):
    model.model_validate(FIXTURES[path])


@pytest.mark.parametrize(
    ("path", "model"),
    [
        (f"{BASE}/evidence", EvidenceResponse),
        (f"{BASE}/votes", VoteResponse),
        ("/notifications", NotificationResponse),
    ],
)
def test_recorded_list_shape_matches_response_model(path: str, model):
    for item in FIXTURES[path]:
        model.model_validate(item)


@pytest.mark.parametrize(
    ("path", "required"),
    [
        (
            f"{BASE}/verdict-history",
            {"commitment_id", "juror_count", "snapshots"},
        ),
        (f"{BASE}/bridging", {"commitment_id", "category", "latest", "history"}),
        (
            "/area/activity",
            {
                "area",
                "civic_count",
                "vendor_count",
                "in_verification_count",
                "in_verification_civic",
                "in_verification_vendor",
                "pins",
            },
        ),
    ],
)
def test_recorded_object_has_required_keys(path: str, required: set[str]):
    payload = FIXTURES[path]
    assert required <= payload.keys(), f"{path} missing {required - payload.keys()}"


def test_recorded_untyped_lists_are_lists():
    for path in ("/area/wards", "/saved"):
        assert isinstance(FIXTURES[path], list)
