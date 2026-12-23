"""'What Works & What Doesn't' Diagnostic Engine for IP Social Insights."""

from __future__ import annotations

import csv
import io
import re
import statistics
from collections import defaultdict
from typing import Any


HOOK_PATTERNS: list[dict[str, Any]] = [
    {
        "id": "numbers_listicle",
        "label": "Angka / Listicle (mis. '5 Cara', 'Top 3')",
        "regex": re.compile(r"(\b\d+\b|\btop\s+\d+\b|\blist\b)", re.IGNORECASE),
    },
    {
        "id": "curiosity_question",
        "label": "Pertanyaan / Rasa Penasaran ('Kenapa', '?', 'Ternyata')",
        "regex": re.compile(
            r"(\?|\bkenapa\b|\bmengapa\b|\bkok\b|\bapakah\b|\bternyata\b|\brahasia\b|\bwhy\b|\bhow\b|\bsecret\b)",
            re.IGNORECASE,
        ),
    },
    {
        "id": "story_series",
        "label": "Storytelling / Serial IP ('Eps', 'Part', 'Kisah', 'POV')",
        "regex": re.compile(
            r"(\beps\b|\bepisode\b|\bpart\b|\bchapter\b|\bkisah\b|\bcerita\b|\bpov\b|\bseason\b|\blore\b|\bbehind\b|\bbalik layar\b)",
            re.IGNORECASE,
        ),
    },
    {
        "id": "conflict_hook",
        "label": "Konflik / Kontras ('VS', 'Gagal', 'Salah', 'Jangan')",
        "regex": re.compile(
            r"(\bvs\.?\b|\bgagal\b|\bsalah\b|\bjangan\b|\bstop\b|\bterburuk\b|\bbahaya\b|\bmistake\b|\bfail\b)",
            re.IGNORECASE,
        ),
    },
    {
        "id": "howto_breakdown",
        "label": "Edukasi / Breakdown ('Cara', 'Bedah', 'Review', 'Tips')",
        "regex": re.compile(
            r"(\bcara\b|\btutorial\b|\bbedah\b|\breview\b|\btips\b|\bbreakdown\b|\banalisis\b|\bguide\b|\bbelajar\b)",
            re.IGNORECASE,
        ),
    },
]

DAY_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

DAY_ID = {
    "Monday": "Senin",
    "Tuesday": "Selasa",
    "Wednesday": "Rabu",
    "Thursday": "Kamis",
    "Friday": "Jumat",
    "Saturday": "Sabtu",
    "Sunday": "Minggu",
    "Unknown": "Tidak diketahui",
}


def _safe_median(values: list[float], default: float = 0.0) -> float:
    cleaned = [v for v in values if v is not None]
    return round(statistics.median(cleaned), 2) if cleaned else default


def _safe_mean(values: list[float], default: float = 0.0) -> float:
    cleaned = [v for v in values if v is not None]
    return round(statistics.mean(cleaned), 2) if cleaned else default


def _detect_hooks(title: str) -> list[str]:
    matched = []
    for p in HOOK_PATTERNS:
        if p["regex"].search(title or ""):
            matched.append(p["id"])
    return matched


def _classify_tier(outlier_score: float) -> str:
    if outlier_score >= 2.0:
        return "Breakout Winner"
    if outlier_score >= 1.25:
        return "Strong Performer"
    if outlier_score >= 0.65:
        return "Baseline"
    return "Underperformer"


def _classify_quadrant(
    ctr: float | None,
    retention: float | None,
    median_ctr: float,
    median_ret: float,
    outlier_score: float,
    platform: str = "YouTube",
) -> tuple[str, str]:
    """Return (quadrant_code, recommended_action_id)."""
    if ctr is not None and retention is not None and median_ctr > 0 and median_ret > 0:
        high_ctr = ctr >= median_ctr
        high_ret = retention >= median_ret
        if high_ctr and high_ret:
            return (
                "Scale Winner",
                "Replikasi pola hook & struktur konten ini menjadi serial lanjutan atau spin-off IP.",
            )
        if high_ctr and not high_ret:
            return (
                "Fix Retention",
                "Judul/thumbnail kuat menarik klik, tapi audiens drop cepat. Evaluasi pacing 30 detik pertama & payoff konten.",
            )
        if not high_ctr and high_ret:
            return (
                "Repackage Gem",
                "Retensi tinggi (audiens suka isinya!), tapi CTR rendah. Segera A/B test thumbnail & judul baru.",
            )
        return (
            "Rethink / Stop",
            "Baik packaging maupun retensi di bawah median IP. Hindari mengulang format/topik serupa tanpa sudut pandang baru.",
        )

    # Fallback when CTR or retention column is unavailable (e.g. manual Instagram / TikTok scrape)
    if outlier_score >= 1.5 if platform.lower() in {"instagram", "tiktok"} else outlier_score >= 2.0:
        return (
            "Scale Winner",
            "Performa jauh di atas median kanal. Replikasi subjek, hook 3 detik pertama, dan sudut cerita ini menjadi seri lanjutan.",
        )
    if outlier_score >= 1.0:
        return (
            "Steady Core",
            (
                "Performa stabil di atas median. Uji variasi hook visual & CTA share/repost agar mendorong distribusi organik lebih luas."
                if platform.lower() in {"instagram", "tiktok"}
                else "Performa stabil. Tambahkan data CTR & Retensi di CSV untuk diagnosis packaging vs isi."
            ),
        )
    return (
        "Audit Needed",
        "Performa di bawah median kanal. Evaluasi kekuatan subjek cerita, visual pembuka 3 detik pertama, dan daya tarik caption/cover.",
    )


def analyze_portfolio(videos: list[dict[str, Any]]) -> dict[str, Any]:
    """Run full 'What Works & What Doesn't' diagnostic analysis across 1 or more IP accounts."""
    if not videos:
        return {
            "summary": {},
            "ip_comparison": [],
            "videos": [],
            "what_works": [],
            "what_doesnt": [],
            "quadrant_counts": {},
            "hook_analysis": [],
            "duration_analysis": [],
            "day_analysis": [],
            "action_plan": [],
        }

    # Group by IP to compute fair per-IP baselines
    by_ip: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for v in videos:
        by_ip[v.get("ip_name", "IP Account 1")].append(v)

    ip_baselines: dict[str, dict[str, float]] = {}
    for ip, items in by_ip.items():
        views_list = [float(x["views"]) for x in items if x.get("views") is not None]
        ctr_list = [float(x["ctr_pct"]) for x in items if x.get("ctr_pct") is not None]
        ret_list = [float(x["avg_view_pct"]) for x in items if x.get("avg_view_pct") is not None]
        ip_baselines[ip] = {
            "median_views": max(_safe_median(views_list, 1.0), 1.0),
            "avg_views": _safe_mean(views_list, 0.0),
            "median_ctr": _safe_median(ctr_list, 0.0),
            "median_retention": _safe_median(ret_list, 0.0),
        }

    enriched: list[dict[str, Any]] = []
    quadrant_counts: dict[str, int] = defaultdict(int)

    for v in videos:
        ip = v.get("ip_name", "IP Account 1")
        base = ip_baselines[ip]
        views = max(int(v.get("views") or 0), 0)
        outlier_score = round(views / base["median_views"], 2) if base["median_views"] > 0 else 0.0
        tier = _classify_tier(outlier_score)
        quadrant, action = _classify_quadrant(
            v.get("ctr_pct"),
            v.get("avg_view_pct"),
            base["median_ctr"],
            base["median_retention"],
            outlier_score,
            platform=v.get("platform", "YouTube"),
        )
        quadrant_counts[quadrant] += 1

        shares = v.get("shares")
        likes = v.get("likes")
        comments = v.get("comments")
        saves = v.get("saves")
        reposts = v.get("reposts")
        subs = v.get("subscribers") or 0

        share_per_1k = round((shares / views) * 1000, 2) if (shares is not None and views > 0) else None
        save_per_1k = round((saves / views) * 1000, 2) if (saves is not None and views > 0) else None
        sub_per_1k = round((subs / views) * 1000, 2) if views > 0 else 0.0

        eng_num = sum(x for x in [likes, comments, shares, saves, reposts] if x is not None)
        has_eng = any(x is not None for x in [likes, comments, shares, saves, reposts])
        engagement_rate_pct = round((eng_num / views) * 100, 2) if (has_eng and views > 0) else None

        hooks = _detect_hooks(v.get("title", ""))

        item = dict(v)
        item.update(
            {
                "outlier_score": outlier_score,
                "performance_tier": tier,
                "diagnostic_quadrant": quadrant,
                "recommended_action": action,
                "share_per_1k": share_per_1k,
                "save_per_1k": save_per_1k,
                "sub_per_1k": sub_per_1k,
                "engagement_rate_pct": engagement_rate_pct,
                "detected_hooks": hooks,
                "title_word_count": len((v.get("title") or "").split()),
                "ip_median_views": base["median_views"],
                "ip_median_ctr": base["median_ctr"],
                "ip_median_retention": base["median_retention"],
            }
        )
        enriched.append(item)

    # Sort enriched by outlier score descending
    enriched.sort(key=lambda x: (x["outlier_score"], x["views"]), reverse=True)

    # Portfolio-wide summary KPIs
    total_views = sum(x["views"] for x in enriched)
    impressions_vals = [x["impressions"] for x in enriched if x["impressions"] is not None]
    shares_vals = [x["shares"] for x in enriched if x["shares"] is not None]
    saves_vals = [x["saves"] for x in enriched if x["saves"] is not None]
    reposts_vals = [x["reposts"] for x in enriched if x["reposts"] is not None]
    ctr_vals = [x["ctr_pct"] for x in enriched if x["ctr_pct"] is not None]
    ret_vals = [x["avg_view_pct"] for x in enriched if x["avg_view_pct"] is not None]
    eng_vals = [x["engagement_rate_pct"] for x in enriched if x["engagement_rate_pct"] is not None]
    share_1k_vals = [x["share_per_1k"] for x in enriched if x["share_per_1k"] is not None]

    summary = {
        "total_videos": len(enriched),
        "total_ips": len(by_ip),
        "total_views": total_views,
        "median_views": _safe_median([float(x["views"]) for x in enriched]),
        "total_impressions": sum(impressions_vals) if impressions_vals else None,
        "total_shares": sum(shares_vals) if shares_vals else None,
        "total_saves": sum(saves_vals) if saves_vals else None,
        "total_reposts": sum(reposts_vals) if reposts_vals else None,
        "total_subscribers": sum(x["subscribers"] for x in enriched),
        "avg_ctr_pct": _safe_mean(ctr_vals) if ctr_vals else None,
        "median_ctr_pct": _safe_median(ctr_vals) if ctr_vals else None,
        "avg_retention_pct": _safe_mean(ret_vals) if ret_vals else None,
        "median_retention_pct": _safe_median(ret_vals) if ret_vals else None,
        "avg_engagement_pct": _safe_mean(eng_vals) if eng_vals else None,
        "avg_share_per_1k": _safe_mean(share_1k_vals) if share_1k_vals else None,
        "breakout_count": sum(1 for x in enriched if x["performance_tier"] == "Breakout Winner"),
        "underperformer_count": sum(1 for x in enriched if x["performance_tier"] == "Underperformer"),
    }

    # Per-IP head-to-head comparison
    ip_comparison: list[dict[str, Any]] = []
    for ip, items in by_ip.items():
        ip_enriched = [x for x in enriched if x["ip_name"] == ip]
        ip_imp = [x["impressions"] for x in ip_enriched if x["impressions"] is not None]
        ip_sh = [x["shares"] for x in ip_enriched if x["shares"] is not None]
        ip_sv = [x["saves"] for x in ip_enriched if x["saves"] is not None]
        ip_rp = [x["reposts"] for x in ip_enriched if x["reposts"] is not None]
        ip_ctr = [x["ctr_pct"] for x in ip_enriched if x["ctr_pct"] is not None]
        ip_ret = [x["avg_view_pct"] for x in ip_enriched if x["avg_view_pct"] is not None]
        ip_eng = [x["engagement_rate_pct"] for x in ip_enriched if x["engagement_rate_pct"] is not None]
        ip_s1k = [x["share_per_1k"] for x in ip_enriched if x["share_per_1k"] is not None]
        ip_sub1k = [x["sub_per_1k"] for x in ip_enriched if x["sub_per_1k"] is not None]
        top_video = max(ip_enriched, key=lambda x: x["outlier_score"])
        ip_comparison.append(
            {
                "ip_name": ip,
                "platform": ip_enriched[0].get("platform", "YouTube"),
                "video_count": len(ip_enriched),
                "total_views": sum(x["views"] for x in ip_enriched),
                "median_views": ip_baselines[ip]["median_views"],
                "total_impressions": sum(ip_imp) if ip_imp else None,
                "total_shares": sum(ip_sh) if ip_sh else None,
                "total_saves": sum(ip_sv) if ip_sv else None,
                "total_reposts": sum(ip_rp) if ip_rp else None,
                "total_subscribers": sum(x["subscribers"] for x in ip_enriched),
                "avg_ctr_pct": _safe_mean(ip_ctr) if ip_ctr else None,
                "avg_retention_pct": _safe_mean(ip_ret) if ip_ret else None,
                "avg_engagement_pct": _safe_mean(ip_eng) if ip_eng else None,
                "avg_share_per_1k": _safe_mean(ip_s1k) if ip_s1k else None,
                "avg_sub_per_1k": _safe_mean(ip_sub1k) if ip_sub1k else None,
                "breakout_count": sum(
                    1 for x in ip_enriched if x["performance_tier"] == "Breakout Winner"
                ),
                "top_video_title": top_video["title"],
                "top_video_outlier": top_video["outlier_score"],
                "top_video_views": top_video["views"],
            }
        )

    # Duration / Format Breakdown
    format_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for x in enriched:
        format_groups[x["format_type"]].append(x)

    duration_analysis = []
    for fmt, items in format_groups.items():
        if fmt == "Unknown" and len(format_groups) > 1:
            continue
        duration_analysis.append(
            {
                "format": fmt,
                "count": len(items),
                "avg_views": round(_safe_mean([float(i["views"]) for i in items])),
                "avg_outlier": _safe_mean([i["outlier_score"] for i in items]),
                "avg_ctr_pct": _safe_mean([i["ctr_pct"] for i in items if i["ctr_pct"] is not None])
                if any(i["ctr_pct"] is not None for i in items)
                else None,
                "avg_retention_pct": _safe_mean(
                    [i["avg_view_pct"] for i in items if i["avg_view_pct"] is not None]
                )
                if any(i["avg_view_pct"] is not None for i in items)
                else None,
                "avg_share_per_1k": _safe_mean(
                    [i["share_per_1k"] for i in items if i["share_per_1k"] is not None]
                )
                if any(i["share_per_1k"] is not None for i in items)
                else None,
            }
        )
    duration_analysis.sort(key=lambda d: d["avg_outlier"], reverse=True)

    # Hook Pattern Breakdown
    hook_analysis = []
    overall_avg_outlier = _safe_mean([x["outlier_score"] for x in enriched], 1.0)
    for p in HOOK_PATTERNS:
        with_p = [x for x in enriched if p["id"] in x["detected_hooks"]]
        without_p = [x for x in enriched if p["id"] not in x["detected_hooks"]]
        if not with_p:
            continue
        avg_out_with = _safe_mean([x["outlier_score"] for x in with_p])
        avg_out_without = _safe_mean([x["outlier_score"] for x in without_p], overall_avg_outlier)
        lift_pct = round(((avg_out_with - avg_out_without) / max(avg_out_without, 0.01)) * 100, 1)
        hook_analysis.append(
            {
                "id": p["id"],
                "label": p["label"],
                "count": len(with_p),
                "avg_views": round(_safe_mean([float(x["views"]) for x in with_p])),
                "avg_outlier": avg_out_with,
                "avg_ctr_pct": _safe_mean([x["ctr_pct"] for x in with_p if x["ctr_pct"] is not None])
                if any(x["ctr_pct"] is not None for x in with_p)
                else None,
                "avg_retention_pct": _safe_mean(
                    [x["avg_view_pct"] for x in with_p if x["avg_view_pct"] is not None]
                )
                if any(x["avg_view_pct"] is not None for x in with_p)
                else None,
                "lift_vs_rest_pct": lift_pct,
                "sample_title": max(with_p, key=lambda x: x["outlier_score"])["title"],
            }
        )
    hook_analysis.sort(key=lambda h: h["lift_vs_rest_pct"], reverse=True)

    # Publish Day Breakdown
    day_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for x in enriched:
        if x["day_of_week"] != "Unknown":
            day_groups[x["day_of_week"]].append(x)

    day_analysis = []
    for day in DAY_ORDER:
        items = day_groups.get(day, [])
        if not items:
            continue
        day_analysis.append(
            {
                "day": day,
                "day_id": DAY_ID.get(day, day),
                "count": len(items),
                "avg_views": round(_safe_mean([float(i["views"]) for i in items])),
                "avg_outlier": _safe_mean([i["outlier_score"] for i in items]),
            }
        )

    # Synthesize "What Works" & "What Doesn't" executive insights
    what_works: list[dict[str, str]] = []
    what_doesnt: list[dict[str, str]] = []

    winners = [x for x in enriched if x["diagnostic_quadrant"] == "Scale Winner"]
    fix_ret = [x for x in enriched if x["diagnostic_quadrant"] == "Fix Retention"]
    repackage = [x for x in enriched if x["diagnostic_quadrant"] == "Repackage Gem"]
    rethink = [x for x in enriched if x["diagnostic_quadrant"] == "Rethink / Stop"]

    if enriched:
        top1 = enriched[0]
        what_works.append(
            {
                "category": "Top Breakout Outlier",
                "headline": f"'{top1['title']}' ({top1['ip_name']}) menembus {top1['outlier_score']}x median kanal",
                "detail": (
                    f"Meraih {top1['views']:,} views"
                    + (f", CTR {top1['ctr_pct']}%" if top1["ctr_pct"] is not None else "")
                    + (f", Retensi {top1['avg_view_pct']}%" if top1["avg_view_pct"] is not None else "")
                    + (f", Share Rate {top1['share_per_1k']}/1K views." if top1["share_per_1k"] is not None else ".")
                ),
            }
        )

    if duration_analysis:
        best_fmt = duration_analysis[0]
        what_works.append(
            {
                "category": "Format & Durasi Pemenang",
                "headline": f"Format {best_fmt['format']} paling konsisten mengangkat performa ({best_fmt['avg_outlier']}x median)",
                "detail": (
                    f"Dari {best_fmt['count']} video, rata-rata meraih {best_fmt['avg_views']:,} views"
                    + (
                        f" dengan retensi rata-rata {best_fmt['avg_retention_pct']}%."
                        if best_fmt["avg_retention_pct"] is not None
                        else "."
                    )
                ),
            }
        )
        if len(duration_analysis) >= 2:
            worst_fmt = duration_analysis[-1]
            if worst_fmt["avg_outlier"] < best_fmt["avg_outlier"] * 0.75:
                what_doesnt.append(
                    {
                        "category": "Format Kurang Efektif",
                        "headline": f"Format {worst_fmt['format']} tertinggal jauh ({worst_fmt['avg_outlier']}x median)",
                        "detail": (
                            f"Rata-rata hanya {worst_fmt['avg_views']:,} views ({worst_fmt['count']} video). "
                            "Pertimbangkan kurangi porsi produksi atau ubah pacing/struktur ceritanya."
                        ),
                    }
                )

    positive_hooks = [h for h in hook_analysis if h["lift_vs_rest_pct"] > 10]
    if positive_hooks:
        best_h = positive_hooks[0]
        what_works.append(
            {
                "category": "Pola Hook & Judul Efektif",
                "headline": f"{best_h['label']} memberi lift +{best_h['lift_vs_rest_pct']}%",
                "detail": (
                    f"Dipakai di {best_h['count']} video dengan rata-rata {best_h['avg_outlier']}x median. "
                    f"Contoh terbaik: \"{best_h['sample_title']}\"."
                ),
            }
        )

    negative_hooks = [h for h in hook_analysis if h["lift_vs_rest_pct"] < -15]
    if negative_hooks:
        worst_h = negative_hooks[-1]
        what_doesnt.append(
            {
                "category": "Pola Judul Melemah",
                "headline": f"{worst_h['label']} performanya {worst_h['lift_vs_rest_pct']}% di bawah rata-rata lain",
                "detail": f"Rata-rata outlier hanya {worst_h['avg_outlier']}x dari {worst_h['count']} video. Perlu eksperimen sudut pandang judul baru.",
            }
        )

    # High shareability insight
    with_shares = [x for x in enriched if x["share_per_1k"] is not None]
    if with_shares:
        top_shared = max(with_shares, key=lambda x: x["share_per_1k"])
        what_works.append(
            {
                "category": "Pemicu Viralitas (Shares)",
                "headline": f"Daya sebar tertinggi: {top_shared['share_per_1k']} shares per 1.000 views",
                "detail": f"Video \"{top_shared['title']}\" ({top_shared['shares']:,} shares). Konten dengan rasio share tinggi adalah mesin pertumbuhan organik terkuat untuk IP.",
            }
        )

    if fix_ret:
        worst_drop = min(fix_ret, key=lambda x: x["avg_view_pct"] or 999)
        what_doesnt.append(
            {
                "category": "Kebocoran Retensi (Hook-Payoff Gap)",
                "headline": f"{len(fix_ret)} video punya CTR tinggi tapi retensi di bawah median",
                "detail": (
                    f"Contoh: \"{worst_drop['title']}\" (CTR {worst_drop['ctr_pct']}%, Retensi hanya {worst_drop['avg_view_pct']}%). "
                    "Penonton tertarik klik, namun kecewa atau bosan di awal video."
                ),
            }
        )

    if repackage:
        best_gem = max(repackage, key=lambda x: x["avg_view_pct"] or 0)
        what_doesnt.append(
            {
                "category": "Hidden Gems Terhambat Packaging",
                "headline": f"{len(repackage)} video retensinya bagus tapi kurang klik (CTR rendah)",
                "detail": (
                    f"Contoh: \"{best_gem['title']}\" (Retensi {best_gem['avg_view_pct']}%, tapi CTR hanya {best_gem['ctr_pct']}%). "
                    "Ini peluang quick-win terbesar: cukup ganti thumbnail & judul tanpa syuting ulang!"
                ),
            }
        )

    if rethink:
        what_doesnt.append(
            {
                "category": "Kandidat Evaluasi / Stop",
                "headline": f"{len(rethink)} video berada di kuadran CTR rendah & Retensi rendah",
                "detail": "Topik dan eksekusi kurang relevan dengan audiens inti IP. Alihkan jam produksi ke format Scale Winner.",
            }
        )

    if day_analysis:
        best_day = max(day_analysis, key=lambda d: d["avg_outlier"])
        what_works.append(
            {
                "category": "Momentum Hari Publikasi",
                "headline": f"Hari {best_day['day_id']} mencatat rata-rata outlier tertinggi ({best_day['avg_outlier']}x)",
                "detail": f"Berdasarkan {best_day['count']} video dengan rata-rata {best_day['avg_views']:,} views.",
            }
        )

    # Prioritized Executive Action Plan
    action_plan = [
        {
            "priority": "P1 — Quick Win (Minggu Ini)",
            "title": f"Repackage {len(repackage)} Video 'Hidden Gem' (Ganti Thumbnail & Judul)",
            "impact": "Meningkatkan views dari aset video yang sudah terbukti retensinya tinggi tanpa biaya produksi baru.",
            "targets": [x["title"] for x in repackage[:3]],
        },
        {
            "priority": "P1 — Scale IP (Produksi Berikutnya)",
            "title": f"Buat Spin-Off / Part Lanjutan dari {min(len(winners), 3)} Video 'Scale Winner'",
            "impact": "Memaksimalkan format & hook yang terbukti menembus ≥2x median views dan mengonversi subscriber.",
            "targets": [x["title"] for x in winners[:3]],
        },
        {
            "priority": "P2 — Audit 30 Detik Pertama",
            "title": f"Bedah Drop-Off pada {len(fix_ret)} Video 'Fix Retention'",
            "impact": "Menyelamatkan traffic dari judul yang sudah sukses menarik klik agar algoritma mendorong distribusi lebih luas.",
            "targets": [x["title"] for x in fix_ret[:3]],
        },
    ]

    return {
        "summary": summary,
        "ip_comparison": ip_comparison,
        "videos": enriched,
        "what_works": what_works,
        "what_doesnt": what_doesnt,
        "quadrant_counts": dict(quadrant_counts),
        "hook_analysis": hook_analysis,
        "duration_analysis": duration_analysis,
        "day_analysis": day_analysis,
        "action_plan": action_plan,
    }


def export_enriched_csv(enriched_videos: list[dict[str, Any]]) -> str:
    """Export analyzed video insights to UTF-8 CSV (with BOM for clean Excel opening)."""
    fieldnames = [
        "ip_name",
        "platform",
        "video_id",
        "title",
        "publish_date",
        "day_of_week",
        "format_type",
        "duration_sec",
        "views",
        "outlier_score",
        "performance_tier",
        "diagnostic_quadrant",
        "impressions",
        "ctr_pct",
        "avg_view_pct",
        "avg_view_duration_sec",
        "watch_time_hours",
        "shares",
        "share_per_1k",
        "saves",
        "save_per_1k",
        "reposts",
        "likes",
        "comments",
        "engagement_rate_pct",
        "subscribers",
        "sub_per_1k",
        "detected_hooks",
        "recommended_action",
        "youtube_url",
    ]
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in enriched_videos:
        out = dict(row)
        out["detected_hooks"] = "; ".join(row.get("detected_hooks") or [])
        writer.writerow(out)
    return buf.getvalue()
