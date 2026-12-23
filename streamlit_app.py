"""Murup — IP Social Insights & 'What Works / What Doesn't' Analyzer (Streamlit Edition).

Ready for 1-click deploy to Streamlit Community Cloud (share.streamlit.io) or local run:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analyzer.diagnostics import analyze_portfolio, export_enriched_csv
from analyzer.retention import (
    analyze_retention_portfolio,
    export_retention_csv,
    parse_retention_from_zip,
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
DATA_DIR = BASE_DIR / "data"
LOCAL_STATE_FILE = DATA_DIR / "workspace_state.json"
DEFAULT_RETENTION_DIR = DATA_DIR / "RETENTION DATA"

QUADRANT_COLORS = {
    "Scale Winner": "#059669",
    "Repackage Gem": "#D97706",
    "Fix Retention": "#7C3AED",
    "Rethink / Stop": "#DC2626",
    "Steady Core": "#2563EB",
    "Audit Needed": "#64748B",
}


st.set_page_config(
    page_title="Murup — IP Content Intelligence & Analyzer",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle executive UI polish
st.markdown(
    """
    <style>
      .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; }
      div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 14px 16px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
      }
      .murup-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 10px;
      }
      .murup-card-green { border-left: 4px solid #059669; }
      .murup-card-red { border-left: 4px solid #DC2626; }
      .murup-card-blue { border-left: 4px solid #2563EB; }
      .murup-cat {
        font-size: 11px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #64748B;
      }
      .murup-head {
        font-size: 14px;
        font-weight: 700;
        color: #0F172A;
        margin: 3px 0;
      }
      .murup-detail {
        font-size: 13px;
        color: #334155;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def _get_secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, default))
    except Exception:
        return default


def _check_optional_password() -> bool:
    """If APP_PASSWORD is set in Streamlit Secrets, require team login."""
    expected = _get_secret("APP_PASSWORD", "").strip()
    if not expected:
        return True
    if st.session_state.get("murup_authenticated"):
        return True

    st.markdown("## 🔐 Murup — IP Content Intelligence")
    st.caption("Dashboard internal perusahaan. Masukkan password tim untuk melanjutkan.")
    pwd = st.text_input("Password Akses", type="password")
    if st.button("Masuk", type="primary"):
        if pwd == expected:
            st.session_state["murup_authenticated"] = True
            st.rerun()
        else:
            st.error("Password salah.")
    return False


def _load_demo_into_session() -> None:
    ip1 = parse_youtube_studio_csv(SAMPLE_IP1_CSV, ip_name="IP Utama (Story & Lore)", platform="YouTube")
    ip2 = parse_youtube_studio_csv(SAMPLE_IP2_CSV, ip_name="IP Kedua (Maskot & Lifestyle)", platform="YouTube")
    st.session_state["is_demo"] = True
    st.session_state["datasets"] = {
        ip1["ip_name"]: ip1,
        ip2["ip_name"]: ip2,
    }
    st.session_state["raw_comments"] = list(SAMPLE_COMMENTS)
    st.session_state["competitors"] = get_sample_competitor_data()
    st.session_state["last_brief_md"] = ""
    st.session_state["last_brief_meta"] = ""


def _init_session_state() -> None:
    if "initialized" in st.session_state:
        return
    st.session_state["initialized"] = True
    st.session_state["retention_records"] = []
    st.session_state["last_brief_md"] = ""
    st.session_state["last_brief_meta"] = ""

    # On local runs, load existing workspace_state.json if available; on Cloud start with Demo 2 IP
    loaded_local = False
    if LOCAL_STATE_FILE.is_file():
        try:
            saved = json.loads(LOCAL_STATE_FILE.read_text(encoding="utf-8"))
            if saved.get("datasets"):
                st.session_state["is_demo"] = bool(saved.get("is_demo", False))
                st.session_state["datasets"] = saved.get("datasets", {})
                st.session_state["raw_comments"] = saved.get("raw_comments", [])
                st.session_state["competitors"] = saved.get("competitors", {})
                st.session_state["retention_records"] = saved.get("retention_records", [])
                loaded_local = True
        except Exception:
            pass

    if not loaded_local:
        _load_demo_into_session()

    if not st.session_state["retention_records"] and DEFAULT_RETENTION_DIR.is_dir():
        st.session_state["retention_records"] = scan_local_retention_folder(
            DEFAULT_RETENTION_DIR, ip_name="HuDocs"
        )


def _fmt_compact(val: Any) -> str:
    if val is None:
        return "—"
    n = float(val)
    if abs(n) >= 1_000_000:
        return f"{n / 1_000_000:.2f}M".replace(".00M", "M")
    if abs(n) >= 1_000:
        return f"{n / 1_000:.1f}K".replace(".0K", "K")
    return f"{int(round(n)):,}"


def _render_insight_cards(items: list[dict[str, str]], variant: str = "green") -> None:
    if not items:
        st.info("Belum cukup sinyal untuk kategori ini.")
        return
    cls = "murup-card-green" if variant == "green" else "murup-card-red"
    for item in items:
        st.markdown(
            f"""
            <div class="murup-card {cls}">
              <div class="murup-cat">{item.get('category', '')}</div>
              <div class="murup-head">{item.get('headline', '')}</div>
              <div class="murup-detail">{item.get('detail', '')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _build_local_brief_md(
    portfolio: dict[str, Any],
    sentiment: dict[str, Any],
    competitors: dict[str, Any],
    retention: dict[str, Any],
    is_demo: bool,
) -> str:
    s = portfolio.get("summary", {})
    lines = [
        "# Laporan Executive Insights — Portfolio IP Media Sosial",
        f"*Dibuat oleh Murup IP Analyzer — {datetime.now().strftime('%d %b %Y, %H:%M')}*",
        "",
    ]
    if is_demo:
        lines.append("> **Catatan:** Laporan ini menggunakan **Dataset Demo 2 IP**. Upload CSV aktual dari sidebar untuk data perusahaan.\n")

    lines += [
        "## 1. Ringkasan Performa Portfolio",
        f"- **Jumlah Akun IP:** {s.get('total_ips', 0)} IP ({s.get('total_videos', 0)} konten)",
        f"- **Total Views:** {s.get('total_views', 0):,} (Median: {s.get('median_views', 0):,.0f} views/konten)",
    ]
    if s.get("total_impressions") is not None:
        lines.append(f"- **Total Impressions:** {s['total_impressions']:,}")
    if s.get("avg_ctr_pct") is not None:
        lines.append(f"- **Rata-rata CTR:** {s['avg_ctr_pct']}%")
    if s.get("avg_retention_pct") is not None:
        lines.append(f"- **Rata-rata Video Retention:** {s['avg_retention_pct']}%")
    if s.get("total_shares") is not None:
        lines.append(f"- **Total Shares:** {s['total_shares']:,} ({s.get('avg_share_per_1k')} per 1K views)")
    if s.get("total_saves") is not None:
        lines.append(f"- **Total Saves:** {s['total_saves']:,}")
    if s.get("total_reposts") is not None:
        lines.append(f"- **Total Reposts:** {s['total_reposts']:,}")
    lines.append(
        f"- **Breakout Winners (≥2x median):** {s.get('breakout_count', 0)} | **Underperformers:** {s.get('underperformer_count', 0)}"
    )

    lines += [
        "",
        "## 2. Perbandingan Head-to-Head Antar IP",
        "| Akun IP | Konten | Total Views | Median Views | Avg CTR | Avg Retensi | Total Shares | Top Breakout |",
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

    lines += ["", "## 4. What Doesn't Work (Kebocoran & Quick Wins)"]
    for d in portfolio.get("what_doesnt", []):
        lines.append(f"- **[{d['category']}] {d['headline']}** — {d['detail']}")

    lines += ["", "## 5. Rencana Aksi Prioritas"]
    for a in portfolio.get("action_plan", []):
        lines.append(f"### {a['priority']}: {a['title']}")
        lines.append(f"- **Dampak:** {a['impact']}")
        if a.get("targets"):
            lines.append("- **Target:** " + "; ".join(f'"{t}"' for t in a["targets"]))

    if retention.get("total_videos", 0) > 0:
        rs = retention["summary"]
        lines += [
            "",
            "## 6. Deep Video Retention & Drop-Off Analysis",
            f"- **Video Retensi:** {rs['total_videos']} video (Est. {rs.get('total_estimated_starts', 0):,} total starts)",
            f"- **Avg Retensi:** {rs['avg_retention_pct']}% | **Hook @10%:** {rs.get('avg_hook_10_pct')}% | **Mid @50%:** {rs.get('avg_mid_50_pct')}% | **End @95%:** {rs.get('avg_end_95_pct')}%",
        ]
        for w in retention.get("what_works", [])[:3]:
            lines.append(f"- **[Winner]** {w['headline']} — {w['detail']}")
        for d in retention.get("what_doesnt", [])[:3]:
            lines.append(f"- **[Leak]** {d['headline']} — {d['detail']}")

    if sentiment.get("total_comments", 0) > 0:
        lines += ["", "## 7. Ringkasan Sentimen Audiens"]
        for b in sentiment.get("summary_bullets", []):
            lines.append(f"- {b}")

    if competitors and competitors.get("top_outliers"):
        lines += ["", "## 8. Benchmark Kanal Serupa (Top Viral Outliers)"]
        for v in competitors["top_outliers"][:5]:
            lines.append(
                f"- **{v['channel_title']}** — \"{v['title']}\" ({v['views']:,} views, **{v['outlier_score']}x** median)"
            )

    return "\n".join(lines)


def main() -> None:
    if not _check_optional_password():
        return

    _init_session_state()

    # ── SIDEBAR ────────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### 📊 Murup Insights")
        st.caption("IP Growth & Content Intelligence")

        # 1-Click Workspace Snapshot Import/Export (loads ALL IPs + Retention + Sentiment + Competitors at once!)
        with st.expander("📦 Muat / Simpan Snapshot Data (.json)", expanded=st.session_state.get("is_demo", False)):
            st.caption("Unggah file `data/workspace_state.json` dari laptop untuk langsung memuat seluruh data **HuDocs & Nyala Lensa** (CSV + Retensi + Sentimen + Kompetitor) sekaligus dalam 1 klik.")
            snap_file = st.file_uploader("Upload workspace_state.json", type=["json"], key="snap_json_uploader")
            if st.button("📥 Muat Semua Data dari Snapshot", type="primary", use_container_width=True):
                if snap_file is None:
                    st.warning("Pilih file `workspace_state.json` terlebih dahulu.")
                else:
                    try:
                        saved = json.loads(snap_file.getvalue().decode("utf-8"))
                        st.session_state["is_demo"] = bool(saved.get("is_demo", False))
                        st.session_state["datasets"] = saved.get("datasets", {})
                        st.session_state["raw_comments"] = saved.get("raw_comments", [])
                        st.session_state["competitors"] = saved.get("competitors", {})
                        st.session_state["retention_records"] = saved.get("retention_records", [])
                        last_ai = saved.get("last_ai_brief") or {}
                        st.session_state["last_brief_md"] = last_ai.get("report_markdown", "")
                        st.session_state["last_brief_meta"] = last_ai.get("provider", "")
                        st.success("Seluruh data snapshot berhasil dimuat!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Gagal membaca JSON snapshot: {exc}")

            snap_export = json.dumps(
                {
                    "is_demo": st.session_state.get("is_demo", False),
                    "datasets": st.session_state.get("datasets", {}),
                    "raw_comments": st.session_state.get("raw_comments", []),
                    "competitors": st.session_state.get("competitors", {}),
                    "retention_records": st.session_state.get("retention_records", []),
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            st.download_button(
                "💾 Unduh Snapshot Saat Ini (.json)",
                data=snap_export,
                file_name="workspace_state.json",
                mime="application/json",
                use_container_width=True,
            )

        # Dataset Upload Panel
        with st.expander("➕ Upload CSV (YouTube / IG / TikTok)", expanded=False):
            up_ip = st.text_input("Nama Akun IP", value="HuDocs", key="up_ip_name")
            up_platform = st.selectbox(
                "Platform",
                ["YouTube", "Instagram", "TikTok"],
                key="up_platform",
            )
            use_window = st.checkbox("Aktifkan filter periode (mis. 60 hari terakhir)", value=False)
            cutoff_str = None
            window_days = None
            if use_window:
                c1, c2 = st.columns(2)
                cutoff_dt = c1.date_input("Cut-off", value=date.today())
                window_days = int(c2.number_input("Hari", min_value=7, max_value=365, value=60))
                cutoff_str = cutoff_dt.strftime("%Y-%m-%d")

            up_file = st.file_uploader(
                "Pilih file CSV (`Table data.csv`, Meta Business Suite, TikTok Studio)",
                type=["csv"],
                key="main_csv_uploader",
            )
            replace_demo = st.checkbox("Ganti data demo saat upload pertama", value=True)

            if st.button("Proses & Tambahkan CSV", type="primary", use_container_width=True):
                if up_file is None:
                    st.warning("Pilih file CSV terlebih dahulu.")
                else:
                    csv_text = up_file.getvalue().decode("utf-8-sig", errors="ignore")
                    parsed = parse_youtube_studio_csv(
                        csv_text,
                        ip_name=up_ip.strip() or "IP Account",
                        platform=up_platform,
                        cutoff_date=cutoff_str,
                        window_days=window_days,
                    )
                    if not parsed["videos"]:
                        st.error("Tidak ada baris konten valid yang terbaca dari CSV tersebut.")
                        for w in parsed.get("warnings", []):
                            st.caption(f"⚠️ {w}")
                    else:
                        if st.session_state["is_demo"] and replace_demo:
                            st.session_state["datasets"] = {}
                            st.session_state["raw_comments"] = []
                            st.session_state["is_demo"] = False
                        ds_key = f"{parsed['ip_name']} ({up_platform})" if up_platform != "YouTube" and up_platform.lower() not in parsed["ip_name"].lower() else parsed["ip_name"]
                        parsed["ip_name"] = ds_key
                        for v in parsed["videos"]:
                            v["ip_name"] = ds_key
                        st.session_state["datasets"][ds_key] = parsed
                        st.success(f"Berhasil memuat {len(parsed['videos'])} konten untuk **{ds_key}**!")
                        for w in parsed.get("warnings", []):
                            st.caption(f"ℹ️ {w}")
                        st.rerun()

        st.divider()

        # Filters
        datasets: dict[str, dict[str, Any]] = st.session_state.get("datasets", {})
        all_ip_names = list(datasets.keys())
        selected_ips = st.multiselect(
            "Filter Akun IP",
            options=all_ip_names,
            default=all_ip_names,
        )

        all_platforms = sorted(
            {
                v.get("platform", "YouTube")
                for ds in datasets.values()
                for v in ds.get("videos", [])
            }
        )
        selected_platforms = st.multiselect(
            "Filter Platform",
            options=all_platforms,
            default=all_platforms,
        )

        st.divider()

        # Active dataset summary & quick actions
        mode_label = "🟡 Mode Demo 2 IP" if st.session_state.get("is_demo") else "🟢 Data Aktual Perusahaan"
        st.markdown(f"**Status:** {mode_label}")
        for name, ds in datasets.items():
            st.caption(f"• {name}: **{len(ds.get('videos', []))}** konten ({ds.get('platform', 'YouTube')})")
        if st.session_state.get("retention_records"):
            st.caption(f"• Video Retention Lab: **{len(st.session_state['retention_records'])}** video")

        col_a, col_b = st.columns(2)
        if col_a.button("🔄 Data Demo", use_container_width=True):
            _load_demo_into_session()
            st.rerun()
        if col_b.button("🗑️ Reset", use_container_width=True):
            st.session_state["is_demo"] = False
            st.session_state["datasets"] = {}
            st.session_state["raw_comments"] = []
            st.session_state["competitors"] = {}
            st.session_state["retention_records"] = []
            st.session_state["last_brief_md"] = ""
            st.rerun()

        if all_ip_names:
            with st.expander("Kelola / Hapus IP"):
                del_ip = st.selectbox("Pilih IP untuk dihapus", all_ip_names)
                if st.button("Hapus IP Terpilih", use_container_width=True):
                    datasets.pop(del_ip, None)
                    st.rerun()

    # ── FILTERED DATA COMPUTATION ──────────────────────────────────────────────
    filtered_videos = [
        v
        for ip_name, ds in datasets.items()
        if ip_name in selected_ips
        for v in ds.get("videos", [])
        if v.get("platform", "YouTube") in selected_platforms
    ]
    portfolio = analyze_portfolio(filtered_videos)
    filtered_comments = [
        c
        for c in st.session_state.get("raw_comments", [])
        if not selected_ips or not c.get("ip_name") or c.get("ip_name") in selected_ips
    ]
    sentiment = analyze_comments(filtered_comments)
    competitors = st.session_state.get("competitors", {})
    retention = analyze_retention_portfolio(st.session_state.get("retention_records", []))

    # ── HEADER ─────────────────────────────────────────────────────────────────
    head_l, head_r = st.columns([3, 1.5])
    with head_l:
        st.title("Murup — IP Content Intelligence & Analyzer")
        st.caption("Analisis performa lintas IP & platform (YouTube, Instagram, TikTok): *What Works, What Doesn't*, Video Retention, Sentimen, & Benchmark Kompetitor.")
    with head_r:
        if portfolio["videos"]:
            st.download_button(
                "⬇ Export CSV Analisis",
                data=export_enriched_csv(portfolio["videos"]).encode("utf-8"),
                file_name="murup_ip_insights_analyzed.csv",
                mime="text/csv",
                type="primary",
                use_container_width=True,
            )

    if st.session_state.get("is_demo"):
        st.warning(
            "**Ini adalah Data Simulasi/Demo** — Data asli **HuDocs & Nyala Lensa** tidak ikut di-push ke GitHub demi privasi perusahaan. "
            "Untuk langsung memuat seluruh data asli yang sudah dikumpulkan kemarin (49 video HuDocs, 10 IG & 10 TikTok Nyala Lensa, 11 kurva retensi, 69 komentar, & kompetitor), "
            "klik **📦 Muat / Simpan Snapshot Data (.json)** di sidebar kiri lalu unggah file `data/workspace_state.json` dari laptop Anda."
        )

    # ── MAIN TABS ──────────────────────────────────────────────────────────────
    tab_over, tab_mat, tab_ret, tab_sent, tab_comp, tab_brief = st.tabs(
        [
            "📊 Executive Overview",
            "🎯 Content Matrix & CSV",
            f"📈 Video Retention Lab ({retention['total_videos']})",
            f"💬 Analisis Sentimen ({sentiment['total_comments']})",
            "🔭 Kanal Serupa",
            "📑 Executive Brief",
        ]
    )

    # ── TAB 1: EXECUTIVE OVERVIEW ──────────────────────────────────────────────
    with tab_over:
        s = portfolio.get("summary", {})
        if not s.get("total_videos"):
            st.warning("Belum ada data konten yang dimuat. Upload CSV di sidebar kiri atau klik **🔄 Data Demo**.")
        else:
            k1, k2, k3, k4, k5, k6 = st.columns(6)
            k1.metric("Total Views", _fmt_compact(s["total_views"]), f"Median {_fmt_compact(s['median_views'])}/konten")
            k2.metric(
                "Impressions",
                _fmt_compact(s.get("total_impressions")),
                f"Avg CTR {s['avg_ctr_pct']}%" if s.get("avg_ctr_pct") is not None else "Opsional di CSV",
            )
            k3.metric(
                "Avg Retention",
                f"{s['avg_retention_pct']}%" if s.get("avg_retention_pct") is not None else "—",
                f"Median {s['median_retention_pct']}%" if s.get("median_retention_pct") is not None else "Watch %",
            )
            k4.metric(
                "Total Shares",
                _fmt_compact(s.get("total_shares")),
                f"{s['avg_share_per_1k']}/1K views" if s.get("avg_share_per_1k") is not None else "Daya sebar",
            )
            k5.metric(
                "Saves / Reposts",
                _fmt_compact(s.get("total_saves") if s.get("total_saves") is not None else s.get("total_reposts")),
                f"+{_fmt_compact(s.get('total_subscribers'))} subs/follows",
            )
            k6.metric(
                "Breakout Winners",
                f"{s['breakout_count']} Konten",
                f"{s['underperformer_count']} underperformer",
            )

            # Head-to-Head IP Comparison
            st.subheader("Perbandingan Head-to-Head Portfolio IP")
            ip_df = pd.DataFrame(portfolio["ip_comparison"])
            if not ip_df.empty:
                show_ip = ip_df[
                    [
                        "ip_name",
                        "video_count",
                        "total_views",
                        "median_views",
                        "avg_ctr_pct",
                        "avg_retention_pct",
                        "total_shares",
                        "avg_share_per_1k",
                        "breakout_count",
                        "top_video_title",
                        "top_video_outlier",
                    ]
                ].rename(
                    columns={
                        "ip_name": "Akun IP",
                        "video_count": "Konten",
                        "total_views": "Total Views",
                        "median_views": "Median Views",
                        "avg_ctr_pct": "Avg CTR (%)",
                        "avg_retention_pct": "Avg Retensi (%)",
                        "total_shares": "Total Shares",
                        "avg_share_per_1k": "Shares / 1K",
                        "breakout_count": "Breakout (≥2x)",
                        "top_video_title": "Top Outlier",
                        "top_video_outlier": "Skor Outlier",
                    }
                )
                st.dataframe(show_ip, use_container_width=True, hide_index=True)

            # What Works vs What Doesn't
            col_w, col_d = st.columns(2)
            with col_w:
                st.subheader("✅ What Works (Formula Pemenang)")
                _render_insight_cards(portfolio["what_works"], variant="green")
            with col_d:
                st.subheader("⚠️ What Doesn't Work (Kebocoran & Quick Wins)")
                _render_insight_cards(portfolio["what_doesnt"], variant="red")

            # Quadrant Scatter + Action Plan
            col_sc, col_ap = st.columns([1.55, 1])
            with col_sc:
                st.subheader("Matriks Diagnosis Konten")
                vdf = pd.DataFrame(portfolio["videos"])
                has_ctr_ret = (
                    not vdf.empty
                    and vdf["ctr_pct"].notna().any()
                    and vdf["avg_view_pct"].notna().any()
                )
                if has_ctr_ret:
                    plot_df = vdf.dropna(subset=["ctr_pct", "avg_view_pct"]).copy()
                    plot_df["size_pt"] = plot_df["outlier_score"].clip(lower=0.4, upper=6.0)
                    fig = px.scatter(
                        plot_df,
                        x="ctr_pct",
                        y="avg_view_pct",
                        size="size_pt",
                        color="diagnostic_quadrant",
                        color_discrete_map=QUADRANT_COLORS,
                        hover_name="title",
                        hover_data={
                            "ip_name": True,
                            "views": ":,",
                            "outlier_score": ":.2f",
                            "ctr_pct": ":.2f",
                            "avg_view_pct": ":.2f",
                            "recommended_action": True,
                            "size_pt": False,
                        },
                        labels={
                            "ctr_pct": "Impressions CTR (%) — Daya Tarik Packaging",
                            "avg_view_pct": "Video Retention (%) — Kualitas Isi",
                            "diagnostic_quadrant": "Kuadran",
                        },
                    )
                    if s.get("median_ctr_pct"):
                        fig.add_vline(x=s["median_ctr_pct"], line_dash="dash", line_color="#64748B")
                    if s.get("median_retention_pct"):
                        fig.add_hline(y=s["median_retention_pct"], line_dash="dash", line_color="#64748B")
                    fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))
                    st.plotly_chart(fig, use_container_width=True)
                elif not vdf.empty and vdf["engagement_rate_pct"].notna().any():
                    plot_df = vdf.dropna(subset=["engagement_rate_pct"]).copy()
                    fig = px.scatter(
                        plot_df,
                        x="views",
                        y="engagement_rate_pct",
                        size=plot_df["outlier_score"].clip(lower=0.4, upper=6.0),
                        color="ip_name",
                        hover_name="title",
                        hover_data={"views": ":,", "outlier_score": ":.2f", "engagement_rate_pct": ":.2f"},
                        labels={
                            "views": "Views",
                            "engagement_rate_pct": "Engagement Rate (%)",
                            "ip_name": "Akun IP",
                        },
                    )
                    fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("Tambahkan kolom CTR & Retention (atau Likes/Comments/Shares) di CSV untuk grafik matriks interaktif.")

            with col_ap:
                st.subheader("Prioritas Rencana Aksi")
                for a in portfolio.get("action_plan", []):
                    targets_html = ""
                    if a.get("targets"):
                        targets_html = "<ul style='margin:6px 0 0 16px;padding:0;font-size:12px'>" + "".join(
                            f"<li>{t}</li>" for t in a["targets"]
                        ) + "</ul>"
                    st.markdown(
                        f"""
                        <div class="murup-card murup-card-blue">
                          <div class="murup-cat" style="color:#2563EB">{a['priority']}</div>
                          <div class="murup-head">{a['title']}</div>
                          <div class="murup-detail">{a['impact']}</div>
                          {targets_html}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            # Hook Patterns & Duration Breakdown
            c_hook, c_dur = st.columns(2)
            with c_hook:
                st.subheader("Pola Hook & Judul Paling Efektif")
                hdf = pd.DataFrame(portfolio.get("hook_analysis", []))
                if not hdf.empty:
                    fig_h = px.bar(
                        hdf,
                        x="avg_outlier",
                        y="label",
                        orientation="h",
                        color="lift_vs_rest_pct",
                        color_continuous_scale=["#DC2626", "#94A3B8", "#059669"],
                        text="avg_outlier",
                        hover_data=["count", "avg_views", "lift_vs_rest_pct", "sample_title"],
                        labels={"avg_outlier": "Rata-rata Outlier (x)", "label": ""},
                    )
                    fig_h.update_traces(texttemplate="%{text:.2f}x", textposition="outside")
                    fig_h.update_layout(height=300, yaxis=dict(autorange="reversed"), coloraxis_showscale=False, margin=dict(l=10, r=30, t=10, b=10))
                    st.plotly_chart(fig_h, use_container_width=True)
                else:
                    st.caption("Belum ada pola hook judul yang terdeteksi.")

            with c_dur:
                st.subheader("Sweet Spot Format & Durasi")
                ddf = pd.DataFrame(portfolio.get("duration_analysis", []))
                if not ddf.empty:
                    fig_d = px.bar(
                        ddf,
                        x="avg_outlier",
                        y="format",
                        orientation="h",
                        text="avg_outlier",
                        color_discrete_sequence=["#2563EB"],
                        hover_data=["count", "avg_views", "avg_retention_pct"],
                        labels={"avg_outlier": "Rata-rata Outlier (x)", "format": ""},
                    )
                    fig_d.update_traces(texttemplate="%{text:.2f}x", textposition="outside")
                    fig_d.update_layout(height=300, yaxis=dict(autorange="reversed"), margin=dict(l=10, r=30, t=10, b=10))
                    st.plotly_chart(fig_d, use_container_width=True)
                else:
                    st.caption("Data durasi tidak tersedia pada dataset ini.")

    # ── TAB 2: CONTENT MATRIX & CSV EXPORT ────────────────────────────────────
    with tab_mat:
        st.subheader("Matriks Lengkap Konten & Diagnosis Per Video")
        if not portfolio["videos"]:
            st.info("Belum ada konten untuk ditampilkan.")
        else:
            f1, f2, f3 = st.columns([2, 1.2, 1.2])
            search_q = f1.text_input("Cari judul / subjek konten", placeholder="Ketik kata kunci...")
            quad_opts = ["Semua Kuadran"] + sorted({v["diagnostic_quadrant"] for v in portfolio["videos"]})
            quad_sel = f2.selectbox("Filter Kuadran", quad_opts)
            tier_opts = ["Semua Tier"] + sorted({v["performance_tier"] for v in portfolio["videos"]})
            tier_sel = f3.selectbox("Filter Tier", tier_opts)

            rows = [
                v
                for v in portfolio["videos"]
                if (quad_sel == "Semua Kuadran" or v["diagnostic_quadrant"] == quad_sel)
                and (tier_sel == "Semua Tier" or v["performance_tier"] == tier_sel)
                and (not search_q or search_q.lower() in (v.get("title", "") + " " + v.get("ip_name", "")).lower())
            ]

            if rows:
                mdf = pd.DataFrame(rows)
                cols = [
                    "ip_name",
                    "platform",
                    "title",
                    "publish_date",
                    "outlier_score",
                    "diagnostic_quadrant",
                    "views",
                    "impressions",
                    "ctr_pct",
                    "avg_view_pct",
                    "shares",
                    "share_per_1k",
                    "saves",
                    "reposts",
                    "likes",
                    "comments",
                    "subscribers",
                    "recommended_action",
                ]
                present_cols = [c for c in cols if c in mdf.columns]
                st.dataframe(
                    mdf[present_cols],
                    use_container_width=True,
                    hide_index=True,
                    height=480,
                )

                d1, d2 = st.columns(2)
                d1.download_button(
                    "⬇ Export Enriched Insights CSV (Lengkap dengan Outlier & Diagnosis)",
                    data=export_enriched_csv(rows).encode("utf-8"),
                    file_name="murup_content_matrix_analyzed.csv",
                    mime="text/csv",
                    type="primary",
                    use_container_width=True,
                )
                d2.download_button(
                    "⬇ Export Standardized Social CSV (Format Rapi Siap Olah)",
                    data=export_cleaned_social_csv(rows).encode("utf-8"),
                    file_name="murup_cleaned_social_data.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            else:
                st.warning("Tidak ada konten yang cocok dengan filter tersebut.")

    # ── TAB 3: VIDEO RETENTION LAB ────────────────────────────────────────────
    with tab_ret:
        st.subheader("📈 Video Retention Lab (Kurva Retensi & Deteksi Drop-Off)")
        st.caption(
            "Untuk upload banyak folder retensi sekaligus di Streamlit Cloud: klik kanan folder **RETENTION DATA** di laptop → **Compress (.zip)** → unggah file `.zip`-nya di sini."
        )

        rc1, rc2, rc3 = st.columns([1.4, 2, 1.2])
        ret_ip_label = rc1.text_input("Nama IP untuk Retensi", value="HuDocs", key="ret_ip_input")
        ret_zip = rc2.file_uploader("Upload Folder Retensi (.zip)", type=["zip"], key="ret_zip_uploader")
        ret_merge = rc3.checkbox("Gabungkan dengan data retensi sebelumnya", value=False)

        b1, b2, b3 = st.columns(3)
        if b1.button("📂 Proses ZIP Folder Retensi", type="primary", use_container_width=True):
            if ret_zip is None:
                st.warning("Pilih file `.zip` berisi folder-folder retensi terlebih dahulu.")
            else:
                new_recs = parse_retention_from_zip(ret_zip.getvalue(), ip_name=ret_ip_label.strip() or "HuDocs")
                if not new_recs:
                    st.error("Tidak ditemukan file `All.csv` atau `Organic.csv` di dalam ZIP tersebut.")
                else:
                    if ret_merge:
                        existing = {
                            (r.get("ip_name", ""), r.get("folder_name", "")): r
                            for r in st.session_state["retention_records"]
                        }
                        for r in new_recs:
                            existing[(r.get("ip_name", ""), r.get("folder_name", ""))] = r
                        st.session_state["retention_records"] = list(existing.values())
                    else:
                        st.session_state["retention_records"] = new_recs
                    st.success(f"Berhasil menganalisis {len(new_recs)} video dari ZIP retensi!")
                    st.rerun()

        if DEFAULT_RETENTION_DIR.is_dir():
            if b2.button("⚡ Scan Folder Lokal data/RETENTION DATA", use_container_width=True):
                recs = scan_local_retention_folder(DEFAULT_RETENTION_DIR, ip_name=ret_ip_label.strip() or "HuDocs")
                st.session_state["retention_records"] = recs
                st.success(f"Berhasil memuat {len(recs)} video dari folder lokal!")
                st.rerun()

        if retention["total_videos"] > 0:
            b3.download_button(
                "⬇ Export CSV Analisis Retensi",
                data=export_retention_csv(retention["videos"]).encode("utf-8"),
                file_name="murup_retention_deep_analysis.csv",
                mime="text/csv",
                use_container_width=True,
            )

            rs = retention["summary"]
            rk1, rk2, rk3, rk4, rk5, rk6 = st.columns(6)
            rk1.metric("Video Dianalisis", f"{rs['total_videos']} Video", f"Est. {_fmt_compact(rs.get('total_estimated_starts'))} starts")
            rk2.metric("Avg Retention", f"{rs['avg_retention_pct']}%", f"Median {rs['median_retention_pct']}%")
            rk3.metric("Hook Hold @10%", f"{rs.get('avg_hook_10_pct')}%", f"Intro drop -{rs.get('avg_hook_drop_0_10')} pt")
            rk4.metric("Mid-Story @50%", f"{rs.get('avg_mid_50_pct')}%", "Daya tahan cerita")
            rk5.metric("Completion @95%", f"{rs.get('avg_end_95_pct')}%", "Sampai akhir")
            vs_yt = rs.get("avg_vs_youtube_pct")
            rk6.metric(
                "vs Benchmark YT",
                f"{'+' if (vs_yt or 0) >= 0 else ''}{vs_yt}%" if vs_yt is not None else "—",
                f"{rs['intro_cliff_count']} drop tajam di 0–10%",
            )

            # Interactive Curve Chart
            st.markdown("#### Kurva Retensi Interaktif (0% – 99%)")
            sel_c1, sel_c2 = st.columns([2, 1.3])
            vid_labels = [f"[{v['avg_retention_pct']}%] {v['title']}" for v in retention["videos"]]
            chosen_idx = sel_c1.selectbox("Pilih Video", range(len(vid_labels)), format_func=lambda i: vid_labels[i])
            curve_mode = sel_c2.selectbox(
                "Mode Overlay Grafik",
                [
                    "Video vs Rata-rata & Top Winners",
                    "Subscribed vs Non-Subscribed",
                    "New Viewers vs Returning Viewers",
                    "Kurva + Grafik Titik Berhenti Menonton",
                ],
            )
            chosen_v = retention["videos"][chosen_idx]
            st.caption(
                f"**Diagnosis:** `{chosen_v['retention_diagnosis']}` · "
                f"Drop terbesar di **Posisi {chosen_v.get('biggest_drop_pos')}% (-{chosen_v.get('biggest_drop_delta')} poin)** · "
                f"{chosen_v['retention_recommendation']}"
            )

            x_pos = list(range(100))
            fig_r = go.Figure()
            fig_r.add_vrect(x0=0, x1=10, fillcolor="#FEF3C7", opacity=0.35, line_width=0, annotation_text="HOOK 0-10%", annotation_position="top left")

            if curve_mode == "Subscribed vs Non-Subscribed":
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["subscribed"], name="Subscribed", line=dict(color="#2563EB", width=2.8)))
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["non_subscribed"], name="Not Subscribed", line=dict(color="#059669", width=2.8)))
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["all"], name="All Viewers", line=dict(color="#94A3B8", width=1.8, dash="dot")))
            elif curve_mode == "New Viewers vs Returning Viewers":
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["new_viewers"], name="New Viewers", line=dict(color="#059669", width=2.8)))
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["returning_viewers"], name="Returning Viewers", line=dict(color="#7C3AED", width=2.8)))
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["all"], name="All Viewers", line=dict(color="#94A3B8", width=1.8, dash="dot")))
            elif curve_mode == "Kurva + Grafik Titik Berhenti Menonton":
                stopped = chosen_v["curves"].get("stopped") or []
                if stopped:
                    fig_r.add_trace(
                        go.Bar(
                            x=x_pos[1:96],
                            y=stopped[1:96],
                            name="Berhenti Menonton (Orang)",
                            yaxis="y2",
                            marker_color="rgba(220, 38, 38, 0.35)",
                        )
                    )
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["all"], name="Video Ini (%)", line=dict(color="#2563EB", width=3)))
                fig_r.add_trace(go.Scatter(x=x_pos, y=retention["portfolio_avg_curve"], name="Rata-rata Portfolio (%)", line=dict(color="#64748B", width=2, dash="dash")))
                fig_r.update_layout(yaxis2=dict(title="Jumlah Berhenti", overlaying="y", side="right", showgrid=False))
            else:
                fig_r.add_trace(go.Scatter(x=x_pos, y=chosen_v["curves"]["all"], name="Video Ini", line=dict(color="#2563EB", width=3)))
                fig_r.add_trace(go.Scatter(x=x_pos, y=retention["portfolio_avg_curve"], name="Rata-rata Portfolio", line=dict(color="#64748B", width=2, dash="dash")))
                fig_r.add_trace(go.Scatter(x=x_pos, y=retention["top_winners_curve"], name="Top Winners Avg", line=dict(color="#059669", width=2, dash="dot")))

            if chosen_v.get("biggest_drop_pos") is not None and chosen_v["curves"]["all"][chosen_v["biggest_drop_pos"]] is not None:
                dp = chosen_v["biggest_drop_pos"]
                fig_r.add_trace(
                    go.Scatter(
                        x=[dp],
                        y=[chosen_v["curves"]["all"][dp]],
                        mode="markers",
                        name=f"Drop Tertajam ({dp}%)",
                        marker=dict(color="#DC2626", size=11, line=dict(color="#FFF", width=2)),
                    )
                )

            fig_r.update_layout(
                height=360,
                hovermode="x unified",
                xaxis_title="Posisi Durasi Video (%)",
                yaxis_title="Audience Retention (%)",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                margin=dict(l=10, r=10, t=35, b=10),
            )
            st.plotly_chart(fig_r, use_container_width=True)

            # Retention Insights + Drop Zones
            rw, rd = st.columns(2)
            with rw:
                st.markdown("#### ✅ Retention Winners")
                _render_insight_cards(retention["what_works"], variant="green")
            with rd:
                st.markdown("#### ⚠️ Retention Leaks")
                _render_insight_cards(retention["what_doesnt"], variant="red")

            zdf = pd.DataFrame(retention.get("common_drop_zones", []))
            if not zdf.empty:
                st.markdown("#### Peta Zona Kehilangan Penonton (Rata-rata Seluruh Video)")
                fig_z = px.bar(
                    zdf,
                    x="zone",
                    y="avg_points_lost",
                    text="avg_points_lost",
                    color="cliff_video_count",
                    color_continuous_scale=["#93C5FD", "#F59E0B", "#DC2626"],
                    labels={"zone": "Zona Durasi", "avg_points_lost": "Rata-rata Poin Hilang", "cliff_video_count": "Jml Video Cliff"},
                )
                fig_z.update_traces(texttemplate="-%{text:.1f} pt", textposition="outside")
                fig_z.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(fig_z, use_container_width=True)

            # Leaderboard Table
            st.markdown("#### Peringkat Retensi Seluruh Video")
            rdf = pd.DataFrame(retention["videos"])
            ret_cols = [
                "ip_name",
                "title",
                "retention_diagnosis",
                "estimated_starts",
                "avg_retention_pct",
                "ret_at_10",
                "ret_at_50",
                "ret_at_95",
                "avg_vs_youtube_pct",
                "biggest_drop_pos",
                "biggest_drop_delta",
                "subscribed_avg_ret",
                "non_subscribed_avg_ret",
            ]
            st.dataframe(rdf[[c for c in ret_cols if c in rdf.columns]], use_container_width=True, hide_index=True)
        else:
            st.info("Belum ada data retensi yang dimuat. Kompres folder `RETENTION DATA` menjadi `.zip` lalu unggah di atas!")

    # ── TAB 4: SENTIMENT ANALYSIS ─────────────────────────────────────────────
    with tab_sent:
        st.subheader("💬 Analisis Sentimen & Suara Audiens (ID & EN)")
        sc1, sc2 = st.columns(2)
        with sc1:
            st.markdown("**Tarik Komentar Otomatis (YouTube Data API Key)**")
            yt_key_sent = st.text_input(
                "YouTube Data API v3 Key",
                value=_get_secret("YOUTUBE_API_KEY"),
                type="password",
                key="yt_key_sent",
                placeholder="AIzaSy... (tanpa OAuth)",
            )
            btn_sc1, btn_sc2 = st.columns(2)
            if btn_sc1.button("🔍 Tarik Komentar dari CSV", type="primary", use_container_width=True):
                if not yt_key_sent.strip():
                    st.error("Masukkan YouTube Data API Key terlebih dahulu.")
                else:
                    with st.spinner("Menarik komentar teratas dari YouTube..."):
                        res = fetch_video_comments(yt_key_sent.strip(), filtered_videos)
                    if res["comments"]:
                        st.session_state["raw_comments"] = res["comments"]
                        st.success(f"Berhasil menarik {len(res['comments'])} komentar!")
                        st.rerun()
                    else:
                        st.warning("; ".join(res.get("warnings") or ["Tidak ada komentar ditemukan."]))
            if btn_sc2.button("Muat Sample Komentar", use_container_width=True):
                st.session_state["raw_comments"] = list(SAMPLE_COMMENTS)
                st.rerun()

        with sc2:
            st.markdown("**Atau Tempel Komentar Manual (1 baris = 1 komentar)**")
            manual_txt = st.text_area(
                "Komentar",
                height=96,
                label_visibility="collapsed",
                placeholder="Sumpah keren banget, lanjut part 2 dong!\nAudionya agak kecil di menit ke-3 tapi isinya daging.",
            )
            if st.button("Analisis Komentar Manual", use_container_width=True):
                lines = [ln.strip() for ln in manual_txt.splitlines() if ln.strip()]
                if not lines:
                    st.warning("Tempel minimal 1 baris komentar.")
                else:
                    default_ip = selected_ips[0] if selected_ips else "IP Account"
                    st.session_state["raw_comments"] = [
                        {
                            "ip_name": default_ip,
                            "video_id": "",
                            "video_title": "Input Manual",
                            "author": f"Viewer #{i}",
                            "likes": 0,
                            "published_at": date.today().strftime("%Y-%m-%d"),
                            "text": ln,
                        }
                        for i, ln in enumerate(lines, start=1)
                    ]
                    st.rerun()

        st.divider()
        if sentiment["total_comments"] == 0:
            st.info("Belum ada komentar untuk dianalisis.")
        else:
            p = sentiment["percentages"]
            nss = sentiment["net_sentiment_score"]
            sm1, sm2, sm3, sm4 = st.columns(4)
            sm1.metric("Total Komentar", sentiment["total_comments"])
            sm2.metric("Positif", f"{p['Positif']}%", f"{sentiment['counts']['Positif']} komentar")
            sm3.metric("Negatif", f"{p['Negatif']}%", f"{sentiment['counts']['Negatif']} komentar")
            sm4.metric("Net Sentiment Score", f"{'+' if nss >= 0 else ''}{nss}")

            ch_s, bul_s = st.columns([1, 1.6])
            with ch_s:
                fig_s = go.Figure(
                    data=[
                        go.Pie(
                            labels=["Positif", "Netral", "Negatif"],
                            values=[
                                sentiment["counts"]["Positif"],
                                sentiment["counts"]["Netral"],
                                sentiment["counts"]["Negatif"],
                            ],
                            hole=0.55,
                            marker_colors=["#059669", "#94A3B8", "#DC2626"],
                        )
                    ]
                )
                fig_s.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(fig_s, use_container_width=True)
            with bul_s:
                for b in sentiment["summary_bullets"]:
                    st.markdown(f"- {b}")
                if sentiment["top_keywords"]:
                    kw_str = " · ".join(f"`#{k['word']} ({k['count']})`" for k in sentiment["top_keywords"][:10])
                    st.markdown(f"**Kata Kunci Teratas:** {kw_str}")
                st.download_button(
                    "⬇ Export CSV Sentimen",
                    data=export_sentiment_csv(sentiment["comments"]).encode("utf-8"),
                    file_name="murup_sentiment_analysis.csv",
                    mime="text/csv",
                )

            rq_c, pn_c = st.columns(2)
            with rq_c:
                st.markdown("#### 💡 Permintaan Konten & Ide Sekuel dari Fans")
                if sentiment["audience_requests"]:
                    for r in sentiment["audience_requests"][:8]:
                        st.success(f'"{r["text"]}" — *{r["author"]} ({r["likes"]} likes)*')
                else:
                    st.caption("Belum terdeteksi permintaan sekuel.")
            with pn_c:
                st.markdown("#### ⚠️ Keluhan Teknis & Pain Points")
                if sentiment["pain_points"]:
                    for r in sentiment["pain_points"][:8]:
                        st.error(f'"{r["text"]}" — *{r["author"]} ({r["likes"]} likes)*')
                else:
                    st.caption("Tidak ada keluhan teknis menonjol.")

    # ── TAB 5: COMPETITOR / SIMILAR CHANNELS ──────────────────────────────────
    with tab_comp:
        st.subheader("🔭 Radar Kanal Serupa & Video Outlier Kompetitor")
        cc1, cc2 = st.columns([1.2, 2])
        yt_key_comp = cc1.text_input(
            "YouTube Data API v3 Key",
            value=_get_secret("YOUTUBE_API_KEY"),
            type="password",
            key="yt_key_comp",
            placeholder="AIzaSy...",
        )
        comp_input = cc2.text_input(
            "Daftar Kanal Serupa (@handle, URL, atau Channel ID — pisahkan koma)",
            placeholder="@asumsiasumsi, @narasi, https://www.youtube.com/@kanalserupa",
        )
        cb1, cb2, cb3 = st.columns(3)
        if cb1.button("🔭 Scan Outlier Kompetitor", type="primary", use_container_width=True):
            channels = [c.strip() for c in comp_input.replace("\n", ",").split(",") if c.strip()]
            if not yt_key_comp.strip():
                st.error("Masukkan YouTube Data API Key.")
            elif not channels:
                st.error("Masukkan minimal 1 `@handle` atau URL kanal kompetitor.")
            else:
                with st.spinner("Memindai video & menghitung outlier kompetitor..."):
                    res = fetch_competitor_channels(yt_key_comp.strip(), channels)
                st.session_state["competitors"] = res
                if res.get("warnings"):
                    for w in res["warnings"]:
                        st.warning(w)
                else:
                    st.success(f"Berhasil memindai {res.get('total_videos_scanned', 0)} video!")
                st.rerun()

        if cb2.button("Muat Demo Kompetitor", use_container_width=True):
            st.session_state["competitors"] = get_sample_competitor_data()
            st.rerun()

        if competitors and competitors.get("all_videos"):
            cb3.download_button(
                "⬇ Export CSV Kompetitor",
                data=export_competitor_csv(competitors["all_videos"]).encode("utf-8"),
                file_name="murup_competitor_outliers.csv",
                mime="text/csv",
                use_container_width=True,
            )

        if competitors and competitors.get("channels"):
            st.markdown("#### Ringkasan Kanal Kompetitor")
            st.dataframe(
                pd.DataFrame(competitors["channels"])[
                    ["channel_title", "subscribers", "median_views", "avg_engagement_pct", "top_outlier_score", "top_outlier_video"]
                ],
                use_container_width=True,
                hide_index=True,
            )

            oc1, oc2 = st.columns([1.6, 1])
            with oc1:
                st.markdown("#### Top Video Outlier di Kanal Serupa")
                odf = pd.DataFrame(competitors.get("top_outliers", []))
                if not odf.empty:
                    st.dataframe(
                        odf[["channel_title", "title", "outlier_score", "views", "engagement_rate_pct", "format_type", "publish_date"]],
                        use_container_width=True,
                        hide_index=True,
                    )
            with oc2:
                st.markdown("#### Pola Hook Pemenang Kompetitor")
                chdf = pd.DataFrame(competitors.get("winning_hook_patterns", []))
                if not chdf.empty:
                    fig_ch = px.bar(
                        chdf,
                        x="outlier_hits",
                        y="label",
                        orientation="h",
                        text="avg_outlier",
                        color_discrete_sequence=["#059669"],
                        labels={"outlier_hits": "Jumlah Video Outlier", "label": ""},
                    )
                    fig_ch.update_traces(texttemplate="avg %{text:.1f}x", textposition="outside")
                    fig_ch.update_layout(height=300, yaxis=dict(autorange="reversed"), margin=dict(l=10, r=40, t=10, b=10))
                    st.plotly_chart(fig_ch, use_container_width=True)
        else:
            st.info("Masukkan YouTube Data API Key dan `@handle` kanal serupa, atau klik **Muat Demo Kompetitor**.")

    # ── TAB 6: EXECUTIVE BRIEF (AI & LOKAL) ───────────────────────────────────
    with tab_brief:
        st.subheader("📑 Generator Executive Brief (Siap Presentasi ke Atasan)")
        bc1, bc2, bc3 = st.columns([1.2, 2, 1.2])
        ai_provider = bc1.selectbox("Mesin AI", ["gemini", "openai"], format_func=lambda x: "Google Gemini (gemini-2.5-flash)" if x == "gemini" else "OpenAI (gpt-4o-mini)")
        default_ai_key = _get_secret("GEMINI_API_KEY") if ai_provider == "gemini" else _get_secret("OPENAI_API_KEY")
        ai_key = bc2.text_input("API Key AI (Opsional — atau simpan di Streamlit Secrets)", value=default_ai_key, type="password")

        gb1, gb2 = st.columns(2)
        if gb1.button("⚡ Buat Executive Brief Lokal (Gratis)", use_container_width=True):
            md = _build_local_brief_md(portfolio, sentiment, competitors, retention, st.session_state.get("is_demo", False))
            st.session_state["last_brief_md"] = md
            st.session_state["last_brief_meta"] = "Murup Local Diagnostic Engine"

        if gb2.button("✨ Sintesis Mendalam dengan AI (termasuk 5 Ide Konten)", type="primary", use_container_width=True):
            if not ai_key.strip():
                st.error("Masukkan Gemini atau OpenAI API Key, atau gunakan tombol Brief Lokal.")
            else:
                with st.spinner(f"Menyusun Executive Brief & 5 ide konten bersama {ai_provider.upper()}..."):
                    res = generate_ai_executive_summary(
                        portfolio_analysis=portfolio,
                        sentiment_analysis=sentiment,
                        competitor_analysis=competitors,
                        provider=ai_provider,
                        api_key=ai_key.strip(),
                        retention_analysis=retention,
                    )
                if res.get("ok"):
                    st.session_state["last_brief_md"] = res["report_markdown"]
                    st.session_state["last_brief_meta"] = f"{res['provider']} ({res['model']})"
                else:
                    st.error(f"Gagal menghasilkan brief AI: {res.get('error')}")

        if st.session_state.get("last_brief_md"):
            st.caption(f"Sumber sintesis: **{st.session_state.get('last_brief_meta', '')}**")
            st.download_button(
                "⬇ Unduh Executive Brief (.md)",
                data=st.session_state["last_brief_md"].encode("utf-8"),
                file_name="murup_executive_brief.md",
                mime="text/markdown",
            )
            st.markdown("---")
            st.markdown(st.session_state["last_brief_md"])
        else:
            st.info("Klik **⚡ Buat Executive Brief Lokal** atau **✨ Sintesis Mendalam dengan AI** untuk membuat laporan presentasi siap kirim.")


if __name__ == "__main__":
    main()
