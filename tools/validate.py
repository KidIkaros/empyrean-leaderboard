#!/usr/bin/env python3
"""Validate leaderboard reports: JSON schema, sanity bounds, and the privacy scan.

The privacy scan is not decoration — this repo is public-by-design and the
entire contribution model depends on reports never carrying paths, usernames,
hostnames, or addresses. A validator that passes a home path fails the project.
"""
import json
import re
import sys
from pathlib import Path

try:
    import jsonschema
except ImportError:
    jsonschema = None

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema" / "v1.schema.json").read_text())

# privacy patterns — any match anywhere in the report is a hard reject
# most-specific first, first match wins per string — mirrors tui/src/leaderboard.ts
PRIVACY_PATTERNS = [
    (re.compile(r"100\.\d{1,3}\.\d{1,3}\.\d{1,3}"), "tailnet address"),
    (re.compile(r"/home/[^\s\"']+"), "absolute home path"),
    (re.compile(r"/Users/[^\s\"']+"), "macos home path"),
    (re.compile(r"/media/[^\s\"']+|/mnt/[^\s\"']+"), "mount path"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "IP address literal"),
    (re.compile(r"[a-zA-Z]:\\\\"), "windows path"),
]

def strings_of(obj, path=""):
    """yield every string value in the report with its json path"""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings_of(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from strings_of(v, f"{path}[{i}]")

def sanity_errors(report):
    errs = []
    m = report.get("metrics", {})
    key = report.get("key", {})
    # physical plausibility — these bounds are generous but reject fantasy numbers
    dec = (m.get("decode_tok_s") or {}).get("median")
    if dec is not None and dec > 2000:
        errs.append(f"decode median {dec} tok/s is physically implausible for any single-GPU config")
    vram = m.get("vram_peak_gib")
    vram_total = (report.get("environment") or {}).get("vram_total_gib")
    if vram is not None and vram_total is not None and vram > vram_total * 1.05:
        errs.append(f"vram peak {vram} exceeds card total {vram_total}")
    if m.get("correctness", {}).get("gate") == "fail":
        errs.append("correctness gate FAIL — a fast-but-wrong config is not a leaderboard entry")
    samples = (m.get("decode_tok_s") or {}).get("samples") or []
    if len(samples) < 2:
        errs.append("decode needs at least 2 samples — a single measurement is noise, not data")
    # median consistency
    if samples and dec is not None:
        s = sorted(samples)
        med = s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2
        if abs(med - dec) > max(0.5, dec * 0.05):
            errs.append(f"stated median {dec} does not match samples median {med:.2f}")
    return errs

def privacy_errors(report):
    errs = []
    for path, s in strings_of(report):
        for pattern, what in PRIVACY_PATTERNS:
            if pattern.search(s):
                errs.append(f"PRIVACY: {what} at {path}: {s[:60]!r}")
                break
    return errs

def validate_file(path):
    errs = []
    try:
        report = json.loads(Path(path).read_text())
    except Exception as e:
        return [f"{path}: not json: {e}"]
    if jsonschema is not None:
        for e in jsonschema.Draft7Validator(SCHEMA).iter_errors(report):
            errs.append(f"{path}: schema: {'/'.join(str(p) for p in e.path)}: {e.message[:120]}")
    else:
        # minimal hand-checks when jsonschema is unavailable
        for req in ("schema", "id", "key", "config", "metrics", "environment", "attribution"):
            if req not in report:
                errs.append(f"{path}: missing {req}")
    errs.extend(f"{path}: {e}" for e in sanity_errors(report))
    errs.extend(f"{path}: {e}" for e in privacy_errors(report))
    # filename must be the report id
    if report.get("id") and Path(path).stem != report["id"]:
        errs.append(f"{path}: filename must be the report id ({report['id']}.json)")
    return errs

def main():
    files = sorted((ROOT / "reports").glob("*.json"))
    if not files:
        print("no reports found")
        return 0
    all_errs = []
    for f in files:
        all_errs.extend(validate_file(f))
    if all_errs:
        for e in all_errs:
            print(f"INVALID: {e}")
        print(f"\n{len(all_errs)} problem(s) across {len(files)} report(s)")
        return 1
    print(f"PASS: {len(files)} report(s) valid — schema, sanity, privacy")
    return 0

if __name__ == "__main__":
    sys.exit(main())
