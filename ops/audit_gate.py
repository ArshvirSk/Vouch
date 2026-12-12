"""Fail the security job on dependency findings that are not accepted yet.

The scans always find something: the wallet, chain and Next.js packages carry
open advisories that we cannot patch in place. The accepted list in
`ops/audit-baseline.json` records what we know about, so a *new* finding fails
the run and an old one does not.

  npm reports      one GHSA advisory per critical finding, read from the URL.
  pip-audit        has no severity levels, so every advisory counts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def ghsa_id(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def npm_critical(path: Path) -> dict[str, str]:
    """Critical advisories from an `npm audit --json` report."""
    report = read_json(path)
    if not isinstance(report.get("vulnerabilities"), dict):
        raise ValueError(f"{path} is not an npm audit report")
    found: dict[str, str] = {}
    for package, item in report["vulnerabilities"].items():
        for via in item.get("via") or []:
            if isinstance(via, dict) and via.get("severity") == "critical":
                advisory = ghsa_id(via.get("url", ""))
                found[advisory] = f"{package} {via.get('range', '')}".strip()
    return found


def pip_advisories(path: Path) -> dict[str, str]:
    """Every advisory from a `pip-audit --format json` report."""
    report = read_json(path)
    if not isinstance(report.get("dependencies"), list):
        raise ValueError(f"{path} is not a pip-audit report")
    found: dict[str, str] = {}
    for dependency in report["dependencies"]:
        for vuln in dependency.get("vulns") or []:
            fixed = ", ".join(vuln.get("fix_versions") or []) or "no fix listed"
            found[vuln["id"]] = f"{dependency['name']} {dependency['version']} (fix: {fixed})"
    return found


def compare(found: dict[str, str], accepted: list[str]) -> tuple[list[str], list[str]]:
    new = sorted(set(found) - set(accepted))
    stale = sorted(set(accepted) - set(found))
    return new, stale


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--npm", action="append", default=[], metavar="NAME=REPORT.json")
    parser.add_argument("--pip", dest="pip_report", type=Path)
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="replace the baseline with what the scans find now, after review",
    )
    args = parser.parse_args()

    baseline = read_json(args.baseline) if args.baseline.exists() else {"npm": {}, "pip": []}
    current: dict[str, dict[str, str]] = {"npm": {}, "pip": {}}

    reports: list[tuple[str, Path, str]] = []
    try:
        for entry in args.npm:
            name, _, report = entry.partition("=")
            reports.append(("npm", Path(report), name))
        if args.pip_report:
            reports.append(("pip", args.pip_report, "pip"))
    except ValueError:
        print("bad --npm value, expected NAME=REPORT.json", file=sys.stderr)
        return 1

    missing = [str(path) for _, path, _ in reports if not path.exists()]
    if missing:
        print("scan report missing, so the scan did not run:", file=sys.stderr)
        for path in missing:
            print(f"  {path}", file=sys.stderr)
        return 1

    try:
        for kind, path, name in reports:
            if kind == "npm":
                current["npm"][name] = npm_critical(path)
            else:
                current["pip"] = pip_advisories(path)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"could not read a scan report: {exc}", file=sys.stderr)
        return 1

    if args.write_baseline:
        written = {
            "npm": {name: sorted(found) for name, found in current["npm"].items()},
            "pip": sorted(current["pip"]),
        }
        args.baseline.write_text(json.dumps(written, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.baseline}")
        baseline = written

    print("### Dependency scan\n")
    print("| Scan | Findings | New | Accepted list no longer matches |")
    print("|---|---|---|---|")

    failed = False
    for name, found in current["npm"].items():
        accepted = (baseline.get("npm") or {}).get(name) or []
        new, stale = compare(found, accepted)
        print(f"| npm {name} (critical) | {len(found)} | {len(new)} | {len(stale)} |")
        for advisory in new:
            print(f"\n- **new, npm {name}**: `{advisory}` — {found[advisory]}")
        for advisory in stale:
            print(f"\n- accepted but gone, npm {name}: `{advisory}` (safe to remove)")
        failed = failed or bool(new)

    accepted_pip = baseline.get("pip") or []
    new_pip, stale_pip = compare(current["pip"], accepted_pip)
    print(f"| pip-audit (all) | {len(current['pip'])} | {len(new_pip)} | {len(stale_pip)} |")
    for advisory in new_pip:
        print(f"\n- **new, pip**: `{advisory}` — {current['pip'][advisory]}")
    for advisory in stale_pip:
        print(f"\n- accepted but gone, pip: `{advisory}` (safe to remove)")
    failed = failed or bool(new_pip)

    if failed:
        print("\nA new finding failed this run. Fix it, or add it to")
        print("`ops/audit-baseline.json` in a reviewed change that says why it is safe.")
        return 1

    print("\nNo new findings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
