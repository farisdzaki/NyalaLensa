#!/usr/bin/env python3
"""Murup — IP Social Insights & 'What Works / What Doesn't' Analyzer Server.

Zero-dependency Python 3 local web application.
Run with: python3 app.py
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import urllib.parse
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from analyzer.diagnostics import analyze_portfolio, export_enriched_csv
from analyzer.retention import (
    analyze_retention_portfolio,
    export_retention_csv,
    parse_retention_from_upload,
    scan_local_retention_folder,
)
from analyzer.sample_data import (
    SAMPLE_COMMENTS,
    SAMPLE_IP1_CSV,
    SAMPLE_IP2_CSV,
    get_sample_competitor_data,
)
from analyzer.sentiment import (
    analyze_comments,
    export_sentiment_csv,
    generate_ai_executive_summary,
)
from analyzer.youtube_api import (
    export_competitor_csv,
    fetch_competitor_channels,
    fetch_video_comments,
)
from analyzer.youtube_csv import export_cleaned_social_csv, parse_youtube_studio_csv


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
STATE_FILE = DATA_DIR / "workspace_state.json"

PORT = int(os.environ.get("MURUP_PORT", "8765"))
HOST = os.environ.get("MURUP_HOST", "127.0.0.1")
APP_VERSION = "v1.4"


def _safe_filename(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in name).strip()
    return cleaned.replace(" ", "_") or "ip_upload"


class AppState:
    """In-memory + JSON-persisted workspace state."""

    def __init__(self, state_file: Path | None = None, auto_discover_retention: bool = True) -> None:
        self.state_file: Path = state_file or STATE_FILE
        self.auto_discover_retention: bool = auto_discover_retention
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        self.is_demo: bool = True
        self.datasets: dict[str, dict[str, Any]] = {}
        self.raw_comments: list[dict[str, Any]] = []
        self.competitors: dict[str, Any] = {}
        self.retention_records: list[dict[str, Any]] = []
        self.last_ai_brief: dict[str, Any] = {}
        self.load_or_init()

    def load_or_init(self) -> None:
        loaded = False
        if self.state_file.exists():
            try:
                saved = json.loads(self.state_file.read_text(encoding="utf-8"))
                self.is_demo = bool(saved.get("is_demo", False))
                self.datasets = saved.get("datasets", {})
                self.raw_comments = saved.get("raw_comments", [])
                self.competitors = saved.get("competitors", {})
                self.retention_records = saved.get("retention_records", [])
                self.last_ai_brief = saved.get("last_ai_brief", {})
                if self.datasets:
                    loaded = True
            except Exception:
                pass
        if not loaded:
            self.load_sample_data()
        # Auto-discover local data/RETENTION DATA folder if no retention data loaded yet
        default_ret_dir = DATA_DIR / "RETENTION DATA"
        if self.auto_discover_retention and not self.retention_records and default_ret_dir.is_dir():
            recs = scan_local_retention_folder(default_ret_dir, ip_name="Hudocs")
            if recs:
                self.retention_records = recs
                self.save()

    def save(self) -> None:
        payload = {
            "is_demo": self.is_demo,
            "datasets": self.datasets,
            "raw_comments": self.raw_comments,
            "competitors": self.competitors,
            "retention_records": self.retention_records,
            "last_ai_brief": self.last_ai_brief,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.state_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_sample_data(self) -> None:
        self.is_demo = True
        ip1 = parse_youtube_studio_csv(SAMPLE_IP1_CSV, ip_name="IP Utama (Story & Lore)")
        ip2 = parse_youtube_studio_csv(SAMPLE_IP2_CSV, ip_name="IP Kedua (Maskot & Lifestyle)")
        self.datasets = {
            ip1["ip_name"]: ip1,
            ip2["ip_name"]: ip2,
        }
        self.raw_comments = list(SAMPLE_COMMENTS)
        self.competitors = get_sample_competitor_data()
        self.last_ai_brief = {}
        self.save()

    def clear_real_mode(self) -> None:
        self.is_demo = False
        self.datasets = {}
        self.raw_comments = []
        self.competitors = {}
        self.last_ai_brief = {}
        self.save()

    def all_videos(self, ip_filter: str | None = None) -> list[dict[str, Any]]:
        vids: list[dict[str, Any]] = []
        for ip_name, ds in self.datasets.items():
            if ip_filter and ip_filter != "ALL" and ip_name != ip_filter:
                continue
            vids.extend(ds.get("videos", []))
        return vids

    def build_response(self, ip_filter: str | None = None) -> dict[str, Any]:
        videos = self.all_videos(ip_filter)
        portfolio = analyze_portfolio(videos)
        comments_filtered = (
            [c for c in self.raw_comments if c.get("ip_name") == ip_filter]
            if ip_filter and ip_filter != "ALL"
            else self.raw_comments
        )
        sentiment = analyze_comments(comments_filtered)
        retention = analyze_retention_portfolio(self.retention_records)
        dataset_meta = [
            {
                "ip_name": name,
                "platform": ds.get("platform", "YouTube"),
                "cutoff_date": ds.get("cutoff_date"),
                "window_days": ds.get("window_days"),
                "video_count": len(ds.get("videos", [])),
                "excluded_count": len(ds.get("excluded_rows", [])),
                "missing_metrics": ds.get("missing_metrics", []),
                "warnings": ds.get("warnings", []),
            }
            for name, ds in self.datasets.items()
        ]
        return {
            "server_version": APP_VERSION,
            "is_demo": self.is_demo,
            "ip_names": list(self.datasets.keys()),
            "dataset_meta": dataset_meta,
            "portfolio": portfolio,
            "sentiment": sentiment,
            "competitors": self.competitors,
            "retention": retention,
            "default_retention_folder_exists": (DATA_DIR / "RETENTION DATA").is_dir(),
            "last_ai_brief": self.last_ai_brief,
        }


def build_local_executive_markdown(state: AppState) -> str:
    """Generate a presentation-ready Markdown Executive Brief locally (zero AI key needed)."""
    data = state.build_response()
    portfolio = data["portfolio"]
    summary = portfolio.get("summary", {})
    sentiment = data["sentiment"]
    comps = data["competitors"]

    lines = [
        "# Laporan Executive Insights — Portfolio IP Media Sosial (YouTube)",
        f"*Dibuat otomatis oleh Murup IP Analyzer — {datetime.now().strftime('%d %b %Y, %H:%M')}*",
        "",
    ]
    if data["is_demo"]:
        lines.append("> **Catatan:** Laporan ini menggunakan **Dataset Demo 2 IP**. Unggah file `Table data.csv` dari YouTube Studio untuk data aktual perusahaan.\n")

    lines += [
        "## 1. Ringkasan Performa Portfolio",
        f"- **Jumlah Akun IP Dianalisis:** {summary.get('total_ips', 0)} IP ({summary.get('total_videos', 0)} video)",
        f"- **Total Views:** {summary.get('total_views', 0):,} (Median: {summary.get('median_views', 0):,.0f} views/video)",
        f"- **Total Impressions:** {summary.get('total_impressions'):,}" if summary.get("total_impressions") is not None else "- **Total Impressions:** *(belum diekspor di CSV)*",
        f"- **Rata-rata CTR:** {summary.get('avg_ctr_pct')}%" if summary.get("avg_ctr_pct") is not None else "- **Rata-rata CTR:** *(belum diekspor di CSV)*",
        f"- **Rata-rata Video Retention:** {summary.get('avg_retention_pct')}%" if summary.get("avg_retention_pct") is not None else "- **Rata-rata Video Retention:** *(belum diekspor di CSV)*",
        f"- **Total Shares:** {summary.get('total_shares'):,} ({summary.get('avg_share_per_1k')} per 1K views)" if summary.get("total_shares") is not None else "- **Total Shares:** *(belum diekspor di CSV)*",
        f"- **Total Saves / Playlist Adds:** {summary.get('total_saves'):,}" if summary.get("total_saves") is not None else "- **Total Saves:** *(belum diekspor di CSV)*",
        f"- **Breakout Winners (≥2x median):** {summary.get('breakout_count', 0)} video | **Underperformers:** {summary.get('underperformer_count', 0)} video",
        "",
        "## 2. Perbandingan Head-to-Head Antar IP",
        "| Akun IP | Video | Total Views | Median Views | Avg CTR | Avg Retensi | Total Shares | Top Breakout |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for ip in portfolio.get("ip_comparison", []):
        ctr = f"{ip['avg_ctr_pct']}%" if ip.get("avg_ctr_pct") is not None else "-"
        ret = f"{ip['avg_retention_pct']}%" if ip.get("avg_retention_pct") is not None else "-"
        sh = f"{ip['total_shares']:,}" if ip.get("total_shares") is not None else "-"
        lines.append(
            f"| {ip['ip_name']} | {ip['video_count']} | {ip['total_views']:,} | {ip['median_views']:,.0f} | {ctr} | {ret} | {sh} | {ip['top_video_title']} ({ip['top_video_outlier']}x) |"
        )

    lines += ["", "## 3. What Works (Formula Pemenang)"]
    for w in portfolio.get("what_works", []):
        lines.append(f"- **[{w['category']}] {w['headline']}** — {w['detail']}")

    lines += ["", "## 4. What Doesn't Work (Kebocoran & Peluang Perbaikan)"]
    for d in portfolio.get("what_doesnt", []):
        lines.append(f"- **[{d['category']}] {d['headline']}** — {d['detail']}")

    lines += ["", "## 5. Rencana Aksi Prioritas"]
    for a in portfolio.get("action_plan", []):
        lines.append(f"### {a['priority']}: {a['title']}")
        lines.append(f"- **Dampak:** {a['impact']}")
        if a.get("targets"):
            lines.append("- **Target Video:** " + "; ".join(f'"{t}"' for t in a["targets"]))

    if sentiment.get("total_comments", 0) > 0:
        lines += [
            "",
            "## 6. Ringkasan Analisis Sentimen Audiens",
        ]
        for b in sentiment.get("summary_bullets", []):
            lines.append(f"- {b}")
        if sentiment.get("audience_requests"):
            lines.append("\n**Top Permintaan Konten dari Fans:**")
            for r in sentiment["audience_requests"][:5]:
                lines.append(f'- *"{r["text"]}"* — ({r["author"]}, {r["likes"]} likes)')

    if comps and comps.get("top_outliers"):
        lines += [
            "",
            "## 7. Benchmark Kanal Serupa (Top Viral Outliers)",
        ]
        for v in comps["top_outliers"][:5]:
            lines.append(
                f"- **{v['channel_title']}** — \"{v['title']}\" ({v['views']:,} views, **{v['outlier_score']}x** median kanal)"
            )

    ret_data = data.get("retention") or {}
    if ret_data.get("total_videos", 0) > 0:
        rs = ret_data.get("summary", {})
        lines += [
            "",
            "## 8. Deep Video Retention & Drop-Off Analysis",
            f"- **Total Video Retensi Dianalisis:** {rs.get('total_videos')} video (Est. {rs.get('total_estimated_starts', 0):,} total starts)",
            f"- **Rata-rata Retensi:** {rs.get('avg_retention_pct')}% | **Posisi 10% (Hook):** {rs.get('avg_hook_10_pct')}% | **Posisi 50%:** {rs.get('avg_mid_50_pct')}% | **Posisi 95%:** {rs.get('avg_end_95_pct')}%",
            f"- **Rata-rata Intro Drop (0%→10%):** -{rs.get('avg_hook_drop_0_10')} poin ({rs.get('intro_cliff_count')} video mengalami drop terbesar di 10% awal)",
        ]
        for w in ret_data.get("what_works", [])[:3]:
            lines.append(f"- **[Retention Winner]** {w['headline']} — {w['detail']}")
        for d in ret_data.get("what_doesnt", [])[:3]:
            lines.append(f"- **[Retention Leak]** {d['headline']} — {d['detail']}")

    lines += [
        "",
        "## 9. Tahap Berikutnya: Integrasi Instagram Graph API",
        "Arsitektur dashboard ini sudah siap menerima metrik Instagram Reels & Feed (`Views`, `Reach`, `Saves`, `Shares`, `Avg Watch Time`, serta `Business Discovery` akun kompetitor) segera setelah akses Meta for Developers disetujui.",
    ]
    return "\n".join(lines)


STATE: AppState | None = None


def get_state() -> AppState:
    global STATE
    if STATE is None:
        STATE = AppState()
    return STATE


class MurupHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler for Murup local dashboard & API."""

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep terminal logs clean and concise
        sys.stderr.write(f"[Murup] {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(
        self,
        raw: bytes,
        content_type: str,
        filename: str | None = None,
        status: int = HTTPStatus.OK,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        get_state()
        assert STATE is not None
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            index_file = STATIC_DIR / "index.html"
            self._send_bytes(index_file.read_bytes(), "text/html; charset=utf-8")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (STATIC_DIR / rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            ctype, _ = mimetypes.guess_type(str(target))
            self._send_bytes(target.read_bytes(), f"{ctype or 'application/octet-stream'}; charset=utf-8")
            return

        if path == "/api/state":
            ip_filter = qs.get("ip", ["ALL"])[0]
            self._send_json(STATE.build_response(ip_filter))
            return

        if path == "/api/export/videos.csv":
            ip_filter = qs.get("ip", ["ALL"])[0]
            portfolio = analyze_portfolio(STATE.all_videos(ip_filter))
            csv_str = export_enriched_csv(portfolio["videos"])
            self._send_bytes(
                csv_str.encode("utf-8"),
                "text/csv; charset=utf-8",
                filename="murup_youtube_insights_analyzed.csv",
            )
            return

        if path == "/api/export/sentiment.csv":
            sentiment = analyze_comments(STATE.raw_comments)
            csv_str = export_sentiment_csv(sentiment["comments"])
            self._send_bytes(
                csv_str.encode("utf-8"),
                "text/csv; charset=utf-8",
                filename="murup_sentiment_analysis.csv",
            )
            return

        if path == "/api/export/competitors.csv":
            vids = (STATE.competitors or {}).get("all_videos", [])
            csv_str = export_competitor_csv(vids)
            self._send_bytes(
                csv_str.encode("utf-8"),
                "text/csv; charset=utf-8",
                filename="murup_competitor_outliers.csv",
            )
            return

        if path == "/api/export/retention.csv":
            ret = analyze_retention_portfolio(STATE.retention_records)
            csv_str = export_retention_csv(ret["videos"])
            self._send_bytes(
                csv_str.encode("utf-8"),
                "text/csv; charset=utf-8",
                filename="murup_retention_deep_analysis.csv",
            )
            return

        if path == "/api/export/executive-brief.md":
            md = build_local_executive_markdown(STATE)
            self._send_bytes(
                md.encode("utf-8"),
                "text/markdown; charset=utf-8",
                filename="murup_executive_brief.md",
            )
            return

        self._send_json({"error": "Endpoint tidak ditemukan"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        get_state()
        assert STATE is not None
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"JSON tidak valid: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/load-sample":
            STATE.load_sample_data()
            self._send_json(STATE.build_response())
            return

        if path == "/api/clear-data":
            STATE.clear_real_mode()
            self._send_json(STATE.build_response())
            return

        if path == "/api/upload-csv":
            ip_name = str(body.get("ip_name") or "IP Account 1").strip()
            platform = str(body.get("platform") or "YouTube").strip()
            csv_text = str(body.get("csv_text") or "")
            replace_demo = bool(body.get("replace_demo", True))
            cutoff_date = str(body.get("cutoff_date") or "").strip() or None
            raw_window = body.get("window_days")
            window_days = int(raw_window) if raw_window not in (None, "", 0, "0") else None

            parsed_ds = parse_youtube_studio_csv(
                csv_text,
                ip_name=ip_name,
                platform=platform,
                cutoff_date=cutoff_date,
                window_days=window_days,
            )
            if not parsed_ds["videos"]:
                self._send_json(
                    {
                        "error": "Tidak ada baris konten valid yang berhasil dibaca dari CSV.",
                        "warnings": parsed_ds["warnings"],
                    },
                    HTTPStatus.BAD_REQUEST,
                )
                return

            if STATE.is_demo and replace_demo:
                STATE.datasets = {}
                STATE.raw_comments = []
                STATE.is_demo = False

            # Persist a safe CSV backup under data/uploads/
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            backup_path = UPLOADS_DIR / f"{_safe_filename(ip_name)}.csv"
            backup_path.write_text(csv_text, encoding="utf-8")
            if platform.lower() in {"instagram", "tiktok"} or parsed_ds.get("excluded_rows"):
                clean_path = UPLOADS_DIR / f"{_safe_filename(ip_name)}_clean.csv"
                clean_path.write_text(export_cleaned_social_csv(parsed_ds["videos"]), encoding="utf-8")

            STATE.datasets[ip_name] = parsed_ds
            STATE.save()
            self._send_json(
                {
                    "ok": True,
                    "uploaded_ip": ip_name,
                    "platform": platform,
                    "video_count": len(parsed_ds["videos"]),
                    "excluded_count": len(parsed_ds.get("excluded_rows", [])),
                    "warnings": parsed_ds["warnings"],
                    "missing_metrics": parsed_ds["missing_metrics"],
                    "state": STATE.build_response(),
                }
            )
            return

        if path == "/api/upload-retention-folder":
            ip_name = str(body.get("ip_name") or "IP Account").strip()
            replace_existing = bool(body.get("replace_existing", True))
            files_payload = body.get("files") or []
            if not files_payload:
                self._send_json({"error": "Tidak ada file CSV yang ditemukan di folder tersebut."}, HTTPStatus.BAD_REQUEST)
                return

            new_records = parse_retention_from_upload(files_payload, ip_name=ip_name)
            if not new_records:
                self._send_json(
                    {
                        "error": "Tidak ada file retensi valid (All.csv / Organic.csv) yang ditemukan di subfolder."
                    },
                    HTTPStatus.BAD_REQUEST,
                )
                return

            if replace_existing:
                STATE.retention_records = new_records
            else:
                # Merge by folder_name + ip_name
                existing_map = {
                    (r.get("ip_name", ""), r.get("folder_name", "")): r for r in STATE.retention_records
                }
                for r in new_records:
                    existing_map[(r.get("ip_name", ""), r.get("folder_name", ""))] = r
                STATE.retention_records = list(existing_map.values())

            STATE.save()
            self._send_json(
                {
                    "ok": True,
                    "loaded_videos": len(new_records),
                    "state": STATE.build_response(),
                }
            )
            return

        if path == "/api/scan-local-retention":
            ip_name = str(body.get("ip_name") or "Hudocs").strip()
            custom_path = str(body.get("folder_path") or "").strip()
            replace_existing = bool(body.get("replace_existing", True))
            target_dir = Path(custom_path) if custom_path else (DATA_DIR / "RETENTION DATA")
            if not target_dir.exists() or not target_dir.is_dir():
                self._send_json(
                    {"error": f"Folder tidak ditemukan: {target_dir}"},
                    HTTPStatus.BAD_REQUEST,
                )
                return

            new_records = scan_local_retention_folder(target_dir, ip_name=ip_name)
            if not new_records:
                self._send_json(
                    {"error": f"Tidak ada data retensi (All.csv / Organic.csv) ditemukan di {target_dir}"},
                    HTTPStatus.BAD_REQUEST,
                )
                return

            if replace_existing:
                STATE.retention_records = new_records
            else:
                existing_map = {
                    (r.get("ip_name", ""), r.get("folder_name", "")): r for r in STATE.retention_records
                }
                for r in new_records:
                    existing_map[(r.get("ip_name", ""), r.get("folder_name", ""))] = r
                STATE.retention_records = list(existing_map.values())

            STATE.save()
            self._send_json(
                {
                    "ok": True,
                    "loaded_videos": len(new_records),
                    "folder_path": str(target_dir),
                    "state": STATE.build_response(),
                }
            )
            return

        if path == "/api/delete-ip":
            ip_name = str(body.get("ip_name") or "").strip()
            if ip_name in STATE.datasets:
                del STATE.datasets[ip_name]
                STATE.save()
            self._send_json(STATE.build_response())
            return

        if path == "/api/analyze-comments":
            mode = str(body.get("mode") or "manual")
            if mode == "sample":
                STATE.raw_comments = list(SAMPLE_COMMENTS)
                STATE.save()
                self._send_json({"ok": True, "state": STATE.build_response()})
                return

            if mode == "youtube_api":
                api_key = str(body.get("api_key") or "").strip()
                if not api_key:
                    self._send_json({"error": "Masukkan YouTube Data API Key terlebih dahulu."}, HTTPStatus.BAD_REQUEST)
                    return
                max_videos = int(body.get("max_videos") or 8)
                max_per_video = int(body.get("max_per_video") or 25)
                videos = STATE.all_videos()
                res = fetch_video_comments(api_key, videos, max_per_video=max_per_video, max_videos=max_videos)
                if res["comments"]:
                    STATE.raw_comments = res["comments"]
                    STATE.save()
                self._send_json(
                    {
                        "ok": True,
                        "fetched_count": len(res["comments"]),
                        "warnings": res["warnings"],
                        "state": STATE.build_response(),
                    }
                )
                return

            # Manual paste / line-by-line comments
            raw_text = str(body.get("text") or "").strip()
            ip_name = str(body.get("ip_name") or (next(iter(STATE.datasets.keys()), "IP Account 1")))
            video_title = str(body.get("video_title") or "Komentar Input Manual")
            if not raw_text:
                self._send_json({"error": "Teks komentar kosong."}, HTTPStatus.BAD_REQUEST)
                return

            lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
            new_comments = [
                {
                    "ip_name": ip_name,
                    "video_id": "",
                    "video_title": video_title,
                    "author": f"Viewer #{i}",
                    "likes": 0,
                    "published_at": datetime.now().strftime("%Y-%m-%d"),
                    "text": ln,
                }
                for i, ln in enumerate(lines, start=1)
            ]
            if body.get("append"):
                STATE.raw_comments.extend(new_comments)
            else:
                STATE.raw_comments = new_comments
            STATE.save()
            self._send_json({"ok": True, "count": len(new_comments), "state": STATE.build_response()})
            return

        if path == "/api/competitors":
            mode = str(body.get("mode") or "youtube_api")
            if mode == "sample":
                STATE.competitors = get_sample_competitor_data()
                STATE.save()
                self._send_json({"ok": True, "state": STATE.build_response()})
                return

            api_key = str(body.get("api_key") or "").strip()
            channels = body.get("channels") or []
            if isinstance(channels, str):
                channels = [c.strip() for c in channels.replace(",", "\n").splitlines() if c.strip()]
            if not api_key:
                self._send_json({"error": "YouTube Data API Key wajib diisi untuk menarik data kanal kompetitor."}, HTTPStatus.BAD_REQUEST)
                return
            if not channels:
                self._send_json({"error": "Masukkan minimal 1 URL / @handle / Channel ID kompetitor."}, HTTPStatus.BAD_REQUEST)
                return

            max_per = int(body.get("max_videos_per_channel") or 20)
            res = fetch_competitor_channels(api_key, channels, max_videos_per_channel=max_per)
            STATE.competitors = res
            STATE.save()
            self._send_json({"ok": True, "state": STATE.build_response()})
            return

        if path == "/api/ai-brief":
            mode = str(body.get("mode") or "local")
            if mode == "local":
                md = build_local_executive_markdown(STATE)
                STATE.last_ai_brief = {
                    "ok": True,
                    "provider": "Murup Local Diagnostic Engine",
                    "model": "Rule & Statistical Pattern Miner",
                    "report_markdown": md,
                }
                STATE.save()
                self._send_json(STATE.last_ai_brief)
                return

            provider = str(body.get("provider") or "gemini")
            api_key = str(body.get("api_key") or "").strip()
            model = str(body.get("model") or "").strip()
            current = STATE.build_response()
            res = generate_ai_executive_summary(
                portfolio_analysis=current["portfolio"],
                sentiment_analysis=current["sentiment"],
                competitor_analysis=current["competitors"],
                provider=provider,
                api_key=api_key,
                model=model,
                retention_analysis=current.get("retention"),
            )
            if res.get("ok"):
                STATE.last_ai_brief = res
                STATE.save()
                self._send_json(res)
            else:
                self._send_json(res, HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "Endpoint POST tidak ditemukan"}, HTTPStatus.NOT_FOUND)


def main() -> None:
    st = get_state()
    # Also write ready-to-inspect sample CSV files into data/ folder
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ip1_file = DATA_DIR / "sample_ip1_youtube.csv"
    ip2_file = DATA_DIR / "sample_ip2_youtube.csv"
    if not ip1_file.exists():
        ip1_file.write_text(SAMPLE_IP1_CSV, encoding="utf-8")
    if not ip2_file.exists():
        ip2_file.write_text(SAMPLE_IP2_CSV, encoding="utf-8")

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((HOST, PORT), MurupHandler)
    print(f"\n🚀 Murup IP Insights Analyzer {APP_VERSION} (Safe Persistence + macOS Keychain TLS) berjalan di: http://{HOST}:{PORT}")
    print(f"   Dataset IP aktif: {', '.join(st.datasets.keys()) or 'Belum ada'} | Data retensi: {len(st.retention_records)} video")
    print("   Tekan Ctrl+C untuk menghentikan server.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
        server.server_close()


if __name__ == "__main__":
    main()
