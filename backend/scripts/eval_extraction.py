"""Measure commitment extraction against a fixed case set.

Runs the live Gemini extraction over backend/eval/extraction_cases.json and
reports how many promises it found, whether each expected keyword appears, and
whether the count is inside the expected range. A case fails when the count is
out of range or a required keyword is missing.

Usage (needs VOUCH_ENABLE_LLM_CHECK=true and VOUCH_GEMINI_API_KEY):

    cd backend && venv/Scripts/python -m scripts.eval_extraction

The JSON report is written to backend/eval/report.json. Exit 1 when a case
fails, so this can run as a regression gate.
"""

import json
import sys
from pathlib import Path

from app.services.llm import LLMDisabledError, LLMEngine

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
CASES_PATH = EVAL_DIR / "extraction_cases.json"
REPORT_PATH = EVAL_DIR / "report.json"


def _haystack(draft) -> str:
    return " ".join(
        [
            draft.statement or "",
            draft.reformulated_condition or "",
        ]
    ).lower()


def evaluate_case(engine: LLMEngine, case: dict) -> dict:
    result = engine.extract_commitments(case["text"])
    drafts = result.commitments
    text = " ".join(_haystack(d) for d in drafts)
    missing = [word for word in case["must_include"] if word.lower() not in text]
    in_range = case["min_count"] <= len(drafts) <= case["max_count"]
    return {
        "id": case["id"],
        "found": len(drafts),
        "expected": [case["min_count"], case["max_count"]],
        "missing_keywords": missing,
        "passed": in_range and not missing,
        "drafts": [
            {
                "statement": d.statement,
                "condition": d.reformulated_condition,
                "confidence": d.confidence,
            }
            for d in drafts
        ],
    }


def main() -> int:
    engine = LLMEngine()
    if not engine.enabled or not engine.client:
        print("LLM extraction is disabled. Set VOUCH_ENABLE_LLM_CHECK=true and a Gemini key.")
        return 1

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        try:
            row = evaluate_case(engine, case)
        except LLMDisabledError:
            print("LLM extraction is disabled.")
            return 1
        rows.append(row)
        mark = "PASS" if row["passed"] else "FAIL"
        print(
            f"[{mark}] {row['id']}: found {row['found']} (expected {row['expected'][0]}-{row['expected'][1]})"
            + (f", missing {row['missing_keywords']}" if row["missing_keywords"] else "")
        )

    passed = sum(1 for row in rows if row["passed"])
    report = {
        "model": engine.model,
        "cases": len(rows),
        "passed": passed,
        "failed": len(rows) - passed,
        "results": rows,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nRESULT: {passed}/{len(rows)} cases passed")
    print(f"Report: {REPORT_PATH}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
