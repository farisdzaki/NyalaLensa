"""Deep Audience Retention Folder Parser & Drop-Off Diagnostic Engine.

Parses nested YouTube Studio per-video retention export folders containing:
- All.csv
- Organic.csv (with 'Compared to other videos (%)')
- Detailed activity.csv (Started watching, Stopped watching, Number of times seen)
- Subscribers and non-subscribers.csv
- New and returning viewers.csv
- New, casual and regular viewers.csv
- Organic and paid traffic.csv
"""

from __future__ import annotations

import csv
import io
import re
import statistics
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace("%", "").replace(",", "")
    if not s or s in {"-", "--", "N/A"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _to_int(val: Any) -> int | None:
    f = _to_float(val)
    return int(round(f)) if f is not None else None


def _clean_video_title(folder_name: str) -> str:
    """Turn filesystem-sanitized folder title into clean readable title."""
    title = folder_name.strip()
    # Common macOS/YouTube Studio replacements: ": " -> "_ ", " | " -> " _ "
    title = re.sub(r"\s+_\s+", " | ", title)
    title = re.sub(r"^([^_]+?)_\s+", r"\1: ", title)
    return title


def _read_csv_rows(text: str) -> list[dict[str, str]]:
    cleaned = text.lstrip("\ufeff")
    if not cleaned.strip():
        return []
    reader = csv.DictReader(io.StringIO(cleaned))
    return [row for row in reader if any(v and v.strip() for v in row.values())]


def _get_col(row: dict[str, str], candidates: list[str]) -> str | None:
    lower_map = {k.strip().lower(): k for k in row.keys() if k}
    for cand in candidates:
        if cand in lower_map:
            return row[lower_map[cand]]
    for cand in candidates:
        for lk, orig in lower_map.items():
            if cand in lk:
                return row[orig]
    return None


def _parse_single_curve(rows: list[dict[str, str]]) -> dict[int, float]:
    out: dict[int, float] = {}
    for row in rows:
        pos = _to_int(_get_col(row, ["video position (%)", "posisi video (%)", "position"]))
        ret = _to_float(
            _get_col(
                row,
                [
                    "absolute audience retention (%)",
                    "retensi penonton absolut (%)",
                    "audience retention (%)",
                ],
            )
        )
        if pos is not None and ret is not None:
            out[pos] = round(ret, 2)
    return out


def _parse_organic_curve(rows: list[dict[str, str]]) -> tuple[dict[int, float], dict[int, float]]:
    abs_map: dict[int, float] = {}
    rel_map: dict[int, float] = {}
    for row in rows:
        pos = _to_int(_get_col(row, ["video position (%)", "posisi video (%)", "position"]))
        ret = _to_float(_get_col(row, ["absolute audience retention (%)", "retensi penonton absolut (%)"]))
        rel = _to_float(_get_col(row, ["compared to other videos (%)", "dibandingkan dengan video lain (%)"]))
        if pos is not None:
            if ret is not None:
                abs_map[pos] = round(ret, 2)
            if rel is not None:
                rel_map[pos] = round(rel, 2)
    return abs_map, rel_map


def _parse_segmented_curves(
    rows: list[dict[str, str]], segment_candidates: list[str]
) -> dict[str, dict[int, float]]:
    segs: dict[str, dict[int, float]] = defaultdict(dict)
    for row in rows:
        pos = _to_int(_get_col(row, ["video position (%)", "posisi video (%)", "position"]))
        seg = _get_col(row, segment_candidates)
        ret = _to_float(_get_col(row, ["absolute audience retention (%)", "retensi penonton absolut (%)"]))
        if pos is not None and seg and ret is not None:
            segs[seg.strip()][pos] = round(ret, 2)
    return dict(segs)


def _parse_detailed_activity(rows: list[dict[str, str]]) -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = {}
    for row in rows:
        pos = _to_int(_get_col(row, ["video position (%)", "posisi video (%)", "position"]))
        started = _to_int(_get_col(row, ["started watching", "mulai menonton"])) or 0
        stopped = _to_int(_get_col(row, ["stopped watching", "berhenti menonton"])) or 0
        seen = _to_int(_get_col(row, ["number of times each moment was seen", "jumlah momen dilihat"])) or 0
        if pos is not None:
            out[pos] = {"started": started, "stopped": stopped, "seen": seen}
    return out


def _curve_to_list(curve_map: dict[int, float]) -> list[float | None]:
    if not curve_map:
        return []
    return [curve_map.get(i) for i in range(100)]


def _mean_non_null(vals: list[float | None]) -> float | None:
    cleaned = [v for v in vals if v is not None]
    return round(statistics.mean(cleaned), 2) if cleaned else None


def parse_video_retention_bundle(
    folder_name: str,
    files_map: dict[str, str],
    ip_name: str = "Hudocs",
) -> dict[str, Any] | None:
    """Parse all CSV files belonging to a single video retention folder."""
    lower_files = {k.lower(): v for k, v in files_map.items()}

    all_curve = _parse_single_curve(_read_csv_rows(lower_files.get("all.csv", "")))
    org_curve, rel_curve = _parse_organic_curve(_read_csv_rows(lower_files.get("organic.csv", "")))

    # Fallback if All.csv absent but Organic.csv exists
    primary = all_curve or org_curve
    if not primary:
        return None

    detailed = _parse_detailed_activity(_read_csv_rows(lower_files.get("detailed activity.csv", "")))
    sub_segs = _parse_segmented_curves(
        _read_csv_rows(lower_files.get("subscribers and non-subscribers.csv", "")),
        ["subscription status", "status langganan"],
    )
    nr_segs = _parse_segmented_curves(
        _read_csv_rows(lower_files.get("new and returning viewers.csv", "")),
        ["new and returning viewers", "penonton baru dan kembali"],
    )
    behavior_segs = _parse_segmented_curves(
        _read_csv_rows(lower_files.get("new, casual and regular viewers.csv", "")),
        ["audience by watch behavior"],
    )
    traffic_segs = _parse_segmented_curves(
        _read_csv_rows(lower_files.get("organic and paid traffic.csv", "")),
        ["audience type", "jenis audiens"],
    )

    curve_all = _curve_to_list(primary)
    curve_rel = _curve_to_list(rel_curve)

    avg_retention = _mean_non_null(curve_all) or 0.0
    avg_relative = _mean_non_null(curve_rel)

    ret_0 = primary.get(0, primary.get(1, 0.0))
    ret_5 = primary.get(5)
    ret_10 = primary.get(10)
    ret_25 = primary.get(25)
    ret_50 = primary.get(50)
    ret_75 = primary.get(75)
    ret_95 = primary.get(95)

    hook_drop_0_10 = round(ret_0 - ret_10, 2) if (ret_0 is not None and ret_10 is not None) else None
    mid_drop_10_50 = round(ret_10 - ret_50, 2) if (ret_10 is not None and ret_50 is not None) else None
    late_drop_50_95 = round(ret_50 - ret_95, 2) if (ret_50 is not None and ret_95 is not None) else None

    # Detect steepest single-step drop-off (between 1% and 94% to ignore end credits)
    biggest_drop_pos = None
    biggest_drop_delta = 0.0
    for pos in range(1, 95):
        prev_v = primary.get(pos - 1)
        curr_v = primary.get(pos)
        if prev_v is not None and curr_v is not None:
            drop = round(prev_v - curr_v, 2)
            if drop > biggest_drop_delta:
                biggest_drop_delta = drop
                biggest_drop_pos = pos

    # Also detect peak stopped-watching moment from Detailed activity.csv (1%..94%)
    peak_stop_pos = None
    peak_stop_count = 0
    total_starts = 0
    peak_seen = 0
    stopped_series: list[int] = []
    started_series: list[int] = []

    if detailed:
        total_starts = detailed.get(0, {}).get("started", 0)
        peak_seen = max((d["seen"] for d in detailed.values()), default=0)
        for pos in range(100):
            d = detailed.get(pos, {"started": 0, "stopped": 0, "seen": 0})
            stopped_series.append(d["stopped"])
            started_series.append(d["started"])
            if 1 <= pos <= 94 and d["stopped"] > peak_stop_count:
                peak_stop_count = d["stopped"]
                peak_stop_pos = pos

    # Detect biggest mid-video spike / re-watch moment (position 5%..92% where curve rises)
    top_spike_pos = None
    top_spike_gain = 0.0
    for pos in range(5, 93):
        prev_v = primary.get(pos - 1)
        curr_v = primary.get(pos)
        if prev_v is not None and curr_v is not None:
            gain = round(curr_v - prev_v, 2)
            if gain > top_spike_gain:
                top_spike_gain = gain
                top_spike_pos = pos

    # Segment averages
    def _seg_avg(seg_dict: dict[str, dict[int, float]], key_match: str) -> float | None:
        for k, cmap in seg_dict.items():
            if k.lower() == key_match.lower():
                return _mean_non_null(_curve_to_list(cmap))
        return None

    sub_avg = _seg_avg(sub_segs, "Subscribed")
    nonsub_avg = _seg_avg(sub_segs, "Not subscribed")
    new_avg = _seg_avg(nr_segs, "New viewers")
    ret_viewer_avg = _seg_avg(nr_segs, "Returning viewers")
    organic_avg = _seg_avg(traffic_segs, "Organic")
    paid_avg = _seg_avg(traffic_segs, "Paid")

    return {
        "folder_name": folder_name,
        "title": _clean_video_title(folder_name),
        "ip_name": ip_name,
        "estimated_starts": total_starts,
        "peak_seen": peak_seen,
        "avg_retention_pct": avg_retention,
        "avg_vs_youtube_pct": avg_relative,
        "ret_at_0": ret_0,
        "ret_at_5": ret_5,
        "ret_at_10": ret_10,
        "ret_at_25": ret_25,
        "ret_at_50": ret_50,
        "ret_at_75": ret_75,
        "ret_at_95": ret_95,
        "hook_drop_0_10": hook_drop_0_10,
        "mid_drop_10_50": mid_drop_10_50,
        "late_drop_50_95": late_drop_50_95,
        "biggest_drop_pos": biggest_drop_pos,
        "biggest_drop_delta": biggest_drop_delta,
        "peak_stop_pos": peak_stop_pos,
        "peak_stop_count": peak_stop_count,
        "top_spike_pos": top_spike_pos,
        "top_spike_gain": top_spike_gain,
        "subscribed_avg_ret": sub_avg,
        "non_subscribed_avg_ret": nonsub_avg,
        "new_viewers_avg_ret": new_avg,
        "returning_viewers_avg_ret": ret_viewer_avg,
        "organic_avg_ret": organic_avg,
        "paid_avg_ret": paid_avg,
        "curves": {
            "all": curve_all,
            "vs_youtube": curve_rel,
            "stopped": stopped_series,
            "started": started_series,
            "subscribed": _curve_to_list(sub_segs.get("Subscribed", {})),
            "non_subscribed": _curve_to_list(sub_segs.get("Not subscribed", {})),
            "new_viewers": _curve_to_list(nr_segs.get("New viewers", {})),
            "returning_viewers": _curve_to_list(nr_segs.get("Returning viewers", {})),
            "casual_viewers": _curve_to_list(behavior_segs.get("Casual viewers", {})),
            "regular_viewers": _curve_to_list(behavior_segs.get("Regular viewers", {})),
        },
        "available_files": sorted(files_map.keys()),
    }


def parse_retention_from_zip(
    zip_bytes: bytes,
    ip_name: str = "HuDocs",
) -> list[dict[str, Any]]:
    """Extract and parse a ZIP archive containing per-video retention subfolders."""
    files_payload: list[dict[str, str]] = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            fname = info.filename
            # Skip macOS metadata artifacts inside ZIPs
            if "__MACOSX" in fname or Path(fname).name.startswith("._"):
                continue
            if not fname.lower().endswith(".csv"):
                continue
            raw_text = zf.read(info).decode("utf-8-sig", errors="ignore")
            files_payload.append(
                {
                    "name": Path(fname).name,
                    "relative_path": fname,
                    "content": raw_text,
                }
            )
    return parse_retention_from_upload(files_payload, ip_name=ip_name)


def parse_retention_from_upload(
    files_payload: list[dict[str, str]],
    ip_name: str = "Hudocs",
) -> list[dict[str, Any]]:
    """Group browser-uploaded folder files (`relative_path`, `content`) by video subfolder."""
    grouped: dict[str, dict[str, str]] = defaultdict(dict)
    for item in files_payload:
        rel = str(item.get("relative_path") or item.get("name") or "").replace("\\", "/")
        content = str(item.get("content") or "")
        if not rel.lower().endswith(".csv") or not content.strip():
            continue
        parts = [p for p in rel.split("/") if p]
        if len(parts) >= 2:
            folder = parts[-2]
            fname = parts[-1]
        else:
            folder = Path(rel).stem
            fname = parts[-1]
        grouped[folder][fname] = content

    records: list[dict[str, Any]] = []
    for folder, fmap in sorted(grouped.items()):
        rec = parse_video_retention_bundle(folder, fmap, ip_name=ip_name)
        if rec:
            records.append(rec)
    return records


def scan_local_retention_folder(
    folder_path: str | Path,
    ip_name: str = "Hudocs",
) -> list[dict[str, Any]]:
    """Scan a local directory containing per-video retention subfolders."""
    root = Path(folder_path)
    if not root.exists() or not root.is_dir():
        return []

    records: list[dict[str, Any]] = []
    # Check immediate subfolders (and also support nested depth 2 if grouped by IP)
    subdirs = sorted([p for p in root.iterdir() if p.is_dir()])
    if not subdirs:
        # Maybe the user pointed directly at a single video folder
        fmap = {f.name: f.read_text(encoding="utf-8-sig", errors="ignore") for f in root.glob("*.csv")}
        rec = parse_video_retention_bundle(root.name, fmap, ip_name=ip_name)
        if rec:
            records.append(rec)
        return records

    for sub in subdirs:
        csv_files = list(sub.glob("*.csv"))
        if csv_files:
            fmap = {f.name: f.read_text(encoding="utf-8-sig", errors="ignore") for f in csv_files}
            rec = parse_video_retention_bundle(sub.name, fmap, ip_name=ip_name)
            if rec:
                records.append(rec)
        else:
            # Recurse one level if organized as Root/<IP>/<VideoTitle>/*.csv
            for nested in sorted([p for p in sub.iterdir() if p.is_dir()]):
                ncsv = list(nested.glob("*.csv"))
                if ncsv:
                    fmap = {f.name: f.read_text(encoding="utf-8-sig", errors="ignore") for f in ncsv}
                    rec = parse_video_retention_bundle(nested.name, fmap, ip_name=sub.name)
                    if rec:
                        records.append(rec)
    return records


def analyze_retention_portfolio(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Synthesize cross-video retention diagnostics, benchmarks, and 'What Works / What Doesn't'."""
    if not records:
        return {
            "total_videos": 0,
            "summary": {},
            "videos": [],
            "portfolio_avg_curve": [],
            "top_winners_curve": [],
            "underperformers_curve": [],
            "what_works": [],
            "what_doesnt": [],
            "common_drop_zones": [],
        }

    avg_rets = [r["avg_retention_pct"] for r in records]
    hook_10s = [r["ret_at_10"] for r in records if r.get("ret_at_10") is not None]
    mid_50s = [r["ret_at_50"] for r in records if r.get("ret_at_50") is not None]
    end_95s = [r["ret_at_95"] for r in records if r.get("ret_at_95") is not None]
    hook_drops = [r["hook_drop_0_10"] for r in records if r.get("hook_drop_0_10") is not None]
    rel_vals = [r["avg_vs_youtube_pct"] for r in records if r.get("avg_vs_youtube_pct") is not None]

    med_avg = round(statistics.median(avg_rets), 2)
    med_hook_10 = round(statistics.median(hook_10s), 2) if hook_10s else 0.0
    med_mid_50 = round(statistics.median(mid_50s), 2) if mid_50s else 0.0

    # Classify each video's retention health relative to the portfolio
    enriched: list[dict[str, Any]] = []
    for r in records:
        item = dict(r)
        r10 = r.get("ret_at_10") or 0.0
        r50 = r.get("ret_at_50") or 0.0
        strong_hook = r10 >= med_hook_10
        strong_story = r50 >= med_mid_50

        if strong_hook and strong_story:
            diag = "Hook & Story Winner"
            rec_text = "Struktur pembuka & pacing cerita kuat sampai tengah/akhir. Jadikan template storytelling utama IP ini."
        elif not strong_hook and strong_story:
            diag = "Strong Story, Leaky Intro"
            rec_text = (
                f"Penonton yang lewat 10% awal sangat betah (50% masih {r50}%), tapi intro kehilangan "
                f"{r.get('hook_drop_0_10')}% poin. Potong/percepat pembukaan 0–10%!"
            )
        elif strong_hook and not strong_story:
            diag = "Strong Hook, Mid-Video Sag"
            rec_text = (
                f"Pembuka kuat ({r10}% bertahan di posisi 10%), namun ritme tengah menurun ke {r50}%. "
                "Tambahkan konflik/re-hook di posisi 20%–35%."
            )
        else:
            diag = "Needs Pacing Audit"
            rec_text = (
                f"Drop tajam terjadi di posisi {r.get('biggest_drop_pos')}% (-{r.get('biggest_drop_delta')} poin). "
                "Evaluasi hook visual awal, alur cerita, dan ketajaman editing."
            )

        item["retention_diagnosis"] = diag
        item["retention_recommendation"] = rec_text
        enriched.append(item)

    enriched.sort(key=lambda x: x["avg_retention_pct"], reverse=True)

    # Aggregate portfolio curves (position 0..99)
    def _avg_curve(subset: list[dict[str, Any]]) -> list[float | None]:
        out = []
        for pos in range(100):
            vals = [
                v["curves"]["all"][pos]
                for v in subset
                if len(v["curves"]["all"]) > pos and v["curves"]["all"][pos] is not None
            ]
            out.append(round(statistics.mean(vals), 2) if vals else None)
        return out

    portfolio_avg_curve = _avg_curve(enriched)
    k = max(1, min(3, len(enriched) // 3 or 1))
    top_winners_curve = _avg_curve(enriched[:k])
    underperformers_curve = _avg_curve(enriched[-k:])

    # Analyze common drop-off zones (buckets: 0-5%, 6-10%, 11-25%, 26-50%, 51-75%, 76-94%)
    zones = [
        ("0%–5% (Opening Hook)", 1, 5),
        ("6%–10% (Intro Setup)", 6, 10),
        ("11%–25% (Act 1)", 11, 25),
        ("26%–50% (Mid-Story)", 26, 50),
        ("51%–75% (Act 2/Climax)", 51, 75),
        ("76%–94% (Ending)", 76, 94),
    ]
    common_drop_zones = []
    for label, lo, hi in zones:
        hits = [v for v in enriched if v.get("biggest_drop_pos") is not None and lo <= v["biggest_drop_pos"] <= hi]
        avg_loss = []
        for v in enriched:
            c = v["curves"]["all"]
            if len(c) > hi and c[lo - 1] is not None and c[hi] is not None:
                avg_loss.append(round(c[lo - 1] - c[hi], 2))
        common_drop_zones.append(
            {
                "zone": label,
                "cliff_video_count": len(hits),
                "avg_points_lost": round(statistics.mean(avg_loss), 2) if avg_loss else 0.0,
            }
        )

    # Automated "What Works" & "What Doesn't" insights for Retention
    what_works: list[dict[str, str]] = []
    what_doesnt: list[dict[str, str]] = []

    best_ret = enriched[0]
    worst_ret = enriched[-1]

    what_works.append(
        {
            "category": "Juara Retensi Keseluruhan",
            "headline": f"\"{best_ret['title']}\" mencatat rata-rata retensi {best_ret['avg_retention_pct']}%",
            "detail": (
                f"Bertahan {best_ret.get('ret_at_10')}% di posisi 10%, {best_ret.get('ret_at_50')}% di tengah video, "
                f"dan {best_ret.get('ret_at_95')}% hingga akhir"
                + (
                    f" ({'+' if (best_ret['avg_vs_youtube_pct'] or 0) >= 0 else ''}{best_ret['avg_vs_youtube_pct']}% vs benchmark YouTube)."
                    if best_ret.get("avg_vs_youtube_pct") is not None
                    else "."
                )
            ),
        }
    )

    best_hook = max(enriched, key=lambda x: x.get("ret_at_10") or 0)
    what_works.append(
        {
            "category": "Hook Pembuka Terkuat (0–10%)",
            "headline": f"\"{best_hook['title']}\" menahan {best_hook.get('ret_at_10')}% penonton melewati 10% awal",
            "detail": f"Hanya turun {best_hook.get('hook_drop_0_10')} poin dari titik awal — jauh lebih ketat dibanding rata-rata portfolio ({round(statistics.mean(hook_drops), 1) if hook_drops else 0} poin).",
        }
    )

    # Subscriber vs Non-Subscriber comparison
    sub_vals = [v["subscribed_avg_ret"] for v in enriched if v.get("subscribed_avg_ret") is not None]
    nonsub_vals = [v["non_subscribed_avg_ret"] for v in enriched if v.get("non_subscribed_avg_ret") is not None]
    if sub_vals and nonsub_vals:
        avg_sub = round(statistics.mean(sub_vals), 1)
        avg_nonsub = round(statistics.mean(nonsub_vals), 1)
        if avg_nonsub > avg_sub:
            what_works.append(
                {
                    "category": "Daya Tarik Audiens Baru (Non-Subscriber)",
                    "headline": f"Penonton Non-Subscriber justru lebih betah ({avg_nonsub}%) dibanding Subscriber ({avg_sub}%)",
                    "detail": "Sinyal kuat bahwa konten Anda punya daya akuisisi audiens baru tinggi! Perkuat CTA subscribe di titik puncak cerita (posisi 60%–80%).",
                }
            )
        else:
            what_works.append(
                {
                    "category": "Loyalitas Core Fans (Subscriber)",
                    "headline": f"Subscriber menonton lebih lama ({avg_sub}%) dibanding Non-Subscriber ({avg_nonsub}%)",
                    "detail": "Komunitas inti sangat terikat dengan IP. Untuk menumbuhkan jangkauan baru, perkuat konteks cepat di 15 detik awal bagi penonton baru.",
                }
            )

    # What doesn't work
    intro_cliffs = sum(1 for v in enriched if v.get("biggest_drop_pos") is not None and v["biggest_drop_pos"] <= 10)
    if intro_cliffs > 0:
        what_doesnt.append(
            {
                "category": "Pola Drop-Off Massal di Intro (0%–10%)",
                "headline": f"{intro_cliffs} dari {len(enriched)} video mengalami drop paling tajam di 10% awal",
                "detail": (
                    f"Rata-rata portfolio kehilangan {round(statistics.mean(hook_drops), 1) if hook_drops else 0} poin di 10% pertama. "
                    "Buka video langsung dengan konflik visual/emosional subjek—hindari bumper logo atau intro narasi terlalu panjang."
                ),
            }
        )

    what_doesnt.append(
        {
            "category": "Retensi Terendah (Perlu Bedah Pacing)",
            "headline": f"\"{worst_ret['title']}\" hanya mencatat rata-rata retensi {worst_ret['avg_retention_pct']}%",
            "detail": (
                f"Drop terbesar terjadi di posisi {worst_ret.get('biggest_drop_pos')}% (-{worst_ret.get('biggest_drop_delta')} poin"
                + (
                    f", {worst_ret['peak_stop_count']:,} penonton berhenti di posisi {worst_ret['peak_stop_pos']}%"
                    if worst_ret.get("peak_stop_count")
                    else ""
                )
                + ")."
            ),
        }
    )

    if rel_vals:
        avg_rel_all = round(statistics.mean(rel_vals), 1)
        if avg_rel_all < 0:
            what_doesnt.append(
                {
                    "category": "Di Bawah Benchmark YouTube (Durasi Sejenis)",
                    "headline": f"Rata-rata retensi organik masih {avg_rel_all}% dibanding video berdurasi sama di YouTube",
                    "detail": "Fokus memperbaiki 10% awal video akan langsung mengangkat skor relatif YouTube dan membuka rekomendasi Browse/Suggested yang jauh lebih besar.",
                }
            )
        else:
            what_works.append(
                {
                    "category": "Unggul dari Benchmark YouTube",
                    "headline": f"Rata-rata retensi organik +{avg_rel_all}% di atas video berdurasi sama di YouTube",
                    "detail": "Kualitas storytelling sudah di atas standar platform—tinggal perkuat packaging (CTR) untuk scale views.",
                }
            )

    summary = {
        "total_videos": len(enriched),
        "avg_retention_pct": round(statistics.mean(avg_rets), 2),
        "median_retention_pct": med_avg,
        "avg_hook_10_pct": round(statistics.mean(hook_10s), 2) if hook_10s else None,
        "avg_mid_50_pct": round(statistics.mean(mid_50s), 2) if mid_50s else None,
        "avg_end_95_pct": round(statistics.mean(end_95s), 2) if end_95s else None,
        "avg_hook_drop_0_10": round(statistics.mean(hook_drops), 2) if hook_drops else None,
        "avg_vs_youtube_pct": round(statistics.mean(rel_vals), 2) if rel_vals else None,
        "total_estimated_starts": sum(r.get("estimated_starts", 0) for r in enriched),
        "intro_cliff_count": intro_cliffs,
    }

    return {
        "total_videos": len(enriched),
        "summary": summary,
        "videos": enriched,
        "portfolio_avg_curve": portfolio_avg_curve,
        "top_winners_curve": top_winners_curve,
        "underperformers_curve": underperformers_curve,
        "what_works": what_works,
        "what_doesnt": what_doesnt,
        "common_drop_zones": common_drop_zones,
    }


def export_retention_csv(enriched_records: list[dict[str, Any]]) -> str:
    """Export per-video retention diagnostics to UTF-8 CSV (Excel-ready)."""
    fieldnames = [
        "ip_name",
        "title",
        "estimated_starts",
        "avg_retention_pct",
        "avg_vs_youtube_pct",
        "ret_at_0",
        "ret_at_5",
        "ret_at_10",
        "ret_at_25",
        "ret_at_50",
        "ret_at_75",
        "ret_at_95",
        "hook_drop_0_10",
        "mid_drop_10_50",
        "late_drop_50_95",
        "biggest_drop_pos",
        "biggest_drop_delta",
        "peak_stop_pos",
        "peak_stop_count",
        "top_spike_pos",
        "top_spike_gain",
        "subscribed_avg_ret",
        "non_subscribed_avg_ret",
        "new_viewers_avg_ret",
        "returning_viewers_avg_ret",
        "retention_diagnosis",
        "retention_recommendation",
    ]
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in enriched_records:
        writer.writerow(row)
    return buf.getvalue()
