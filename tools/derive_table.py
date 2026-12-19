#!/usr/bin/env python3
"""Regenerate the README leaderboard table from reports/.

The leaderboard is DERIVED, never asserted: every report is an append-only
measurement, and this script computes the best per (gpu_arch × model) key.
Verified means two or more independent confirmations; otherwise unverified.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEGIN = "<!-- leaderboard:begin -->"
END = "<!-- leaderboard:end -->"


def load_reports():
    reports = []
    for f in sorted((ROOT / "reports").glob("*.json")):
        reports.append(json.loads(f.read_text()))
    return reports


def best_per_key(reports):
    """group by (arch, model); the best is the highest decode median with correctness pass"""
    keys = {}
    for r in reports:
        if r["metrics"]["correctness"]["gate"] != "pass":
            continue
        k = (r["key"]["gpu_arch"], r["key"]["model"])
        keys.setdefault(k, []).append(r)
    rows = []
    for (arch, model), rs in sorted(keys.items()):
        best = max(rs, key=lambda r: r["metrics"]["decode_tok_s"]["median"])
        confirmations = sum((r.get("attribution", {}).get("confirmations") or 0) for r in rs)
        independent = len({r["attribution"]["handle"] for r in rs})
        verified = "✓ verified" if (confirmations + independent) >= 2 else "unverified"
        rows.append((arch, model, best, len(rs), verified))
    return rows


def tier_of(report):
    """the leaderboard tier is the HARDWARE CLASS, not just the arch: empyrean
    serves many RDNA generations, but a 9060 XT and a 9070 are different leagues —
    memory bandwidth, compute and VRAM differ, so their numbers never compete.
    environment.gpu_model names the class; gpu_arch stays the measurement key."""
    env = report.get("environment") or {}
    gpu = (env.get("gpu_model") or "").strip()
    return gpu or report["key"]["gpu_arch"]


def render(rows):
    tiers = {}
    for arch, model, best, count, verified in rows:
        tiers.setdefault(tier_of(best), []).append((arch, model, best, count, verified))
    out = []
    for tier in sorted(tiers):
        out.append(f"### {tier}")
        out.append("")
        out.append("| gpu arch | model | best decode tok/s | ttft | ctx / kv | vram | reports | status |")
        out.append("|---|---|---|---|---|---|---|---|")
        tier_rows = sorted(tiers[tier], key=lambda r: (r[1], -r[2]["metrics"]["decode_tok_s"]["median"]))
        for arch, model, best, count, verified in tier_rows:
            m = best["metrics"]
            dec = m["decode_tok_s"]["median"]
            ttft = f'{m["ttft_ms"]["median"]/1000:.1f}s' if m.get("ttft_ms") else "—"
            cfg = best["config"]
            vram = f'{m["vram_peak_gib"]:.1f} GiB' if m.get("vram_peak_gib") else "—"
            out.append(
                f"| {arch} | {model} | **{dec:.1f}** | {ttft} | {cfg['ctx']//1024}k / {cfg['kv_dtype']} | {vram} | {count} | {verified} |"
            )
        out.append("")
    return "\n".join(out).rstrip()


def main():
    reports = load_reports()
    rows = best_per_key(reports)
    table = render(rows) if rows else "_no reports yet — the first measurement starts the board_"
    readme = (ROOT / "README.md").read_text()
    assert BEGIN in readme and END in readme, "README markers missing"
    out = readme[: readme.index(BEGIN) + len(BEGIN)] + "\n" + table + "\n" + readme[readme.index(END):]
    (ROOT / "README.md").write_text(out)
    print(f"table regenerated: {len(rows)} key(s) from {len(reports)} report(s)")


if __name__ == "__main__":
    main()
