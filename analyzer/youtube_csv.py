"""Robust parser for YouTube Studio Analytics CSV exports (English & Indonesian)."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timedelta
from typing import Any


# Flexible header alias mapping supporting English & Indonesian YouTube Studio + Manual IG/TikTok CSV exports
COLUMN_ALIASES: dict[str, list[str]] = {
    "video_id": ["content", "konten", "video id", "video_id", "post id", "id"],
    "video_url": ["video link", "post link", "link", "url", "video_url"],
    "title": [
        "video title",
        "judul video",
        "subjek konten",
        "subjek",
        "nama konten",
        "topik",
        "caption",
        "title",
        "judul",
    ],
    "publish_time": [
        "video publish time",
        "waktu publikasi video",
        "tanggal upload",
        "tgl upload",
        "upload date",
        "post date",
        "post time",
        "upload time",
        "publish time",
        "published",
        "tanggal publikasi",
        "tanggal",
        "tgl",
        "date",
    ],
    "duration_sec": ["duration", "durasi", "video length", "duration (seconds)", "duration_sec"],
    "views": ["views", "video views", "total views", "penayangan", "view", "ditonton", "plays", "play"],
    "watch_time_hours": [
        "watch time (hours)",
        "waktu tonton (jam)",
        "total play time (hours)",
        "watch time",
        "watch_time_hours",
    ],
    "subscribers": [
        "subscribers",
        "subscriber",
        "pelanggan",
        "subs",
        "follows",
        "follow",
        "followers",
        "new followers",
        "pengikut",
    ],
    "impressions": ["impressions", "tayangan", "impression"],
    "ctr_pct": [
        "impressions click-through rate (%)",
        "rasio klik-tayang tayangan (%)",
        "impressions ctr (%)",
        "ctr (%)",
        "ctr",
        "ctr_pct",
    ],
    "avg_view_pct": [
        "average percentage viewed (%)",
        "persentase penayangan rata-rata (%)",
        "persentase tontonan rata-rata (%)",
        "average percentage viewed",
        "watched full video",
        "watched full video (%)",
        "full video watch rate",
        "completion rate",
        "selesai menonton",
        "retention (%)",
        "video retention (%)",
        "avg_view_pct",
    ],
    "avg_view_duration_sec": [
        "average view duration",
        "durasi tonton rata-rata",
        "average watch time",
        "avg. watch time",
        "avg watch time (s)",
        "avg watch time",
        "rata-rata waktu tonton",
        "avg view duration",
        "avg_view_duration_sec",
    ],
    "shares": ["shares", "total shares", "dibagikan", "berbagi", "share"],
    "likes": ["likes", "total likes", "suka", "like"],
    "comments": [
        "comments added",
        "komentar ditambahkan",
        "total comments",
        "comments",
        "komentar",
    ],
    "saves": [
        "videos added to playlists",
        "video ditambahkan ke playlist",
        "saves",
        "saved",
        "favorites",
        "favorite",
        "favourites",
        "bookmarks",
        "bookmarked",
        "add to favorites",
        "disimpan",
        "favorit",
    ],
    "reposts": ["reposts", "repost", "remixes", "remix"],
    "profile_views": ["profile views", "kunjungan profil", "profile_views"],
    "unique_viewers": ["unique viewers", "penonton unik"],
}

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "mei": 5,
    "jun": 6, "jul": 7, "aug": 8, "agu": 8, "agt": 8,
    "sep": 9, "oct": 10, "okt": 10, "nov": 11, "dec": 12, "des": 12,
}


def _normalize_header(header: str) -> str:
    return re.sub(r"\s+", " ", header.strip().lower().replace("\ufeff", ""))


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in {"-", "--", "N/A", "n/a", "null", "None"}:
        return None
    text = text.replace("%", "").replace(" ", "")
    # Handle Indonesian vs English decimal/thousand separators carefully
    # e.g., "1,234.56" or "1.234,56" or "12,5" or "1,234"
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            # 1.234,56 -> 1234.56
            text = text.replace(".", "").replace(",", ".")
        else:
            # 1,234.56 -> 1234.56
            text = text.replace(",", "")
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            # Likely decimal comma (e.g. "45,8" in Indonesian locale)
            text = text.replace(",", ".")
        else:
            # Likely thousands separator (e.g. "1,234")
            text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _parse_duration_seconds(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in {"-", "--"}:
        return None
    if ":" in text:
        parts = text.split(":")
        try:
            nums = [float(p) for p in parts]
            if len(nums) == 3:
                return nums[0] * 3600 + nums[1] * 60 + nums[2]
            if len(nums) == 2:
                return nums[0] * 60 + nums[1]
        except ValueError:
            return None
    # Handle formats like "45s", "1m 12s", "24.5s" from TikTok Studio
    m_dur = re.match(r"^(?:(\d+(?:\.\d+)?)\s*m)?\s*(?:(\d+(?:\.\d+)?)\s*s)?$", text.lower())
    if m_dur and (m_dur.group(1) or m_dur.group(2)):
        return float(m_dur.group(1) or 0) * 60.0 + float(m_dur.group(2) or 0)
    return _parse_number(text)


def _parse_date(raw: Any, default_year: int | None = None) -> dict[str, str]:
    if not raw:
        return {"iso": "", "day_of_week": "Unknown", "month": ""}
    text = str(raw).strip()
    if not text or text in {"-", "--"}:
        return {"iso": "", "day_of_week": "Unknown", "month": ""}

    # Try standard formats first (prioritize DD/MM/YY & DD/MM/YYYY for Indonesian spreadsheets)
    formats = [
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%d/%m/%y",
        "%d/%m/%Y",
        "%d-%m-%y",
        "%d-%m-%Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d %b %Y",
        "%d %B %Y",
        "%m/%d/%Y",
        "%m/%d/%y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(text, fmt)
            return {
                "iso": dt.strftime("%Y-%m-%d"),
                "day_of_week": dt.strftime("%A"),
                "month": dt.strftime("%Y-%m"),
            }
        except ValueError:
            continue

    # Try Indonesian month names (e.g. "12 Agu 2026" or "Agu 12, 2026")
    cleaned = text.replace(",", "").strip()
    tokens = cleaned.split()
    if len(tokens) == 3:
        try:
            # Pattern: DD Mon YYYY
            m1 = MONTH_MAP.get(tokens[1][:3].lower())
            if m1 and tokens[0].isdigit() and tokens[2].isdigit():
                dt = datetime(int(tokens[2]), m1, int(tokens[0]))
                return {
                    "iso": dt.strftime("%Y-%m-%d"),
                    "day_of_week": dt.strftime("%A"),
                    "month": dt.strftime("%Y-%m"),
                }
            # Pattern: Mon DD YYYY
            m0 = MONTH_MAP.get(tokens[0][:3].lower())
            if m0 and tokens[1].isdigit() and tokens[2].isdigit():
                dt = datetime(int(tokens[2]), m0, int(tokens[1]))
                return {
                    "iso": dt.strftime("%Y-%m-%d"),
                    "day_of_week": dt.strftime("%A"),
                    "month": dt.strftime("%Y-%m"),
                }
        except ValueError:
            pass

    # Handle yearless TikTok Overview dates like "October 21" or "21 Okt"
    if len(tokens) == 2:
        year = default_year or datetime.now().year
        try:
            m0 = MONTH_MAP.get(tokens[0][:3].lower())
            if m0 and tokens[1].isdigit():
                dt = datetime(year, m0, int(tokens[1]))
                return {
                    "iso": dt.strftime("%Y-%m-%d"),
                    "day_of_week": dt.strftime("%A"),
                    "month": dt.strftime("%Y-%m"),
                }
            m1 = MONTH_MAP.get(tokens[1][:3].lower())
            if m1 and tokens[0].isdigit():
                dt = datetime(year, m1, int(tokens[0]))
                return {
                    "iso": dt.strftime("%Y-%m-%d"),
                    "day_of_week": dt.strftime("%A"),
                    "month": dt.strftime("%Y-%m"),
                }
        except ValueError:
            pass

    return {"iso": text, "day_of_week": "Unknown", "month": ""}


def _map_columns(headers: list[str]) -> dict[str, str]:
    normalized = {_normalize_header(h): h for h in headers}
    mapped: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapped[canonical] = normalized[alias]
                break
        if canonical not in mapped:
            # Partial substring fallback for slightly different Studio exports
            for norm_h, orig_h in normalized.items():
                if any(alias in norm_h for alias in aliases if len(alias) >= 5):
                    mapped[canonical] = orig_h
                    break
    return mapped


def _extract_table_rows(cleaned_text: str, delimiter: str) -> tuple[list[str], list[dict[str, str]]]:
    """Locate the real header row (skipping leading blank spreadsheet rows/cols) and return dicts."""
    all_rows = list(csv.reader(io.StringIO(cleaned_text), delimiter=delimiter))
    if not all_rows:
        return [], []

    best_idx = 0
    best_score = -1
    for i, row in enumerate(all_rows[:12]):
        non_empty = [c for c in row if c and c.strip()]
        if len(non_empty) < 2:
            continue
        score = len(_map_columns(row))
        if score > best_score:
            best_score = score
            best_idx = i

    raw_headers = all_rows[best_idx]
    valid_col_indices = [idx for idx, h in enumerate(raw_headers) if h and h.strip()]
    headers = [raw_headers[idx].strip() for idx in valid_col_indices]
    prelim_map = _map_columns(raw_headers)
    title_col_idx: int | None = None
    if "title" in prelim_map:
        for idx, h in enumerate(raw_headers):
            if h == prelim_map["title"]:
                title_col_idx = idx
                break

    dict_rows: list[dict[str, str]] = []
    expected_len = len(raw_headers)
    for row in all_rows[best_idx + 1 :]:
        if not any(cell.strip() for cell in row):
            continue
        # Repair broken TikTok Studio rows where unescaped quotes inside caption split the title column
        if len(row) > expected_len and title_col_idx is not None:
            right_count = expected_len - title_col_idx - 1
            left_part = row[:title_col_idx]
            if right_count > 0:
                right_part = row[-right_count:]
                mid_part = delimiter.join(row[title_col_idx : len(row) - right_count])
            else:
                right_part = []
                mid_part = delimiter.join(row[title_col_idx:])
            row = left_part + [mid_part] + right_part

        entry: dict[str, str] = {}
        for h, col_idx in zip(headers, valid_col_indices):
            entry[h] = row[col_idx].strip() if col_idx < len(row) else ""
        dict_rows.append(entry)
    return headers, dict_rows


def _clean_display_title(raw_title: str, max_len: int = 105) -> str:
    """Shorten overly long TikTok/IG captions into a clean, readable title for dashboard tables."""
    text = re.sub(r"\s+", " ", (raw_title or "")).strip()
    if len(text) <= max_len:
        return text
    # Strip trailing Photo by / hashtags block if present
    no_tags = re.split(r"\s*(?:Photo\s*[Bb]y\s*:?|#\w+)", text, maxsplit=1)[0].strip()
    candidate = no_tags if len(no_tags) >= 25 else text
    # Prefer first sentence if reasonably concise
    first_sent = re.split(r"(?<=[.!?])\s+", candidate, maxsplit=1)[0].strip()
    if 25 <= len(first_sent) <= max_len:
        return first_sent
    if len(candidate) <= max_len:
        return candidate
    return candidate[: max_len - 1].rstrip(" ,;:-") + "…"


def parse_youtube_studio_csv(
    csv_text: str,
    ip_name: str = "IP Account 1",
    platform: str = "YouTube",
    cutoff_date: str | None = None,
    window_days: int | None = None,
) -> dict[str, Any]:
    """Parse YouTube Studio Table data.csv or manual Instagram/TikTok CSV into normalized records.

    Handles UTF-8 BOM, leading blank rows/columns from Sheets/Excel exports, Total summary row,
    empty template rows, English & Indonesian headers, DD/MM/YY dates, HH:MM:SS durations,
    and optional rolling date-window filtering (e.g., 60 days ending on cutoff_date).
    """
    cleaned_text = csv_text.lstrip("\ufeff")
    if not cleaned_text.strip():
        return {
            "ip_name": ip_name,
            "platform": platform,
            "videos": [],
            "detected_columns": {},
            "missing_metrics": [],
            "excluded_rows": [],
            "warnings": ["File CSV kosong."],
        }

    # Auto-detect delimiter (comma vs semicolon)
    sample = cleaned_text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","

    headers, rows = _extract_table_rows(cleaned_text, delimiter)
    col_map = _map_columns(headers)

    videos: list[dict[str, Any]] = []
    excluded_rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    skipped_total = False
    skipped_empty_templates = 0

    # Parse optional date window filter
    cutoff_dt: datetime | None = None
    start_dt: datetime | None = None
    inferred_year: int | None = None
    if cutoff_date:
        parsed_cut = _parse_date(cutoff_date)
        if parsed_cut["iso"] and len(parsed_cut["iso"]) == 10:
            try:
                cutoff_dt = datetime.strptime(parsed_cut["iso"], "%Y-%m-%d")
                inferred_year = cutoff_dt.year
                if window_days and window_days > 0:
                    start_dt = cutoff_dt - timedelta(days=int(window_days))
            except ValueError:
                cutoff_dt = None

    is_daily_series = "title" not in col_map and "publish_time" in col_map and "views" in col_map

    if "views" not in col_map and "title" not in col_map:
        warnings.append(
            "Format kolom tidak dikenali. Pastikan file CSV memiliki minimal kolom judul/subjek konten (atau tanggal harian) dan views."
        )

    slug = re.sub(r"[^a-z0-9]+", "_", f"{platform}_{ip_name}".lower()).strip("_") or "item"
    day_id_map = {
        "Monday": "Senin",
        "Tuesday": "Selasa",
        "Wednesday": "Rabu",
        "Thursday": "Kamis",
        "Friday": "Jumat",
        "Saturday": "Sabtu",
        "Sunday": "Minggu",
    }

    for idx, row in enumerate(rows, start=1):
        raw_id = str(row.get(col_map.get("video_id", ""), "")).strip()
        raw_title = str(row.get(col_map.get("title", ""), "")).strip()

        # Skip YouTube Studio's summary "Total" row
        if raw_id.lower() in {"total", "jumlah"} or raw_title.lower() in {"total", "jumlah"} or (
            not raw_title and raw_id.lower() in {"total", "jumlah"}
        ):
            skipped_total = True
            continue

        raw_views = _parse_number(row.get(col_map.get("views", "")))
        raw_date_cell = str(row.get(col_map.get("publish_time", ""), "")).strip()
        # Skip empty template rows (e.g., rows with only "No" = 24, 25, ... and blank title & views)
        if not raw_title and raw_views is None:
            skipped_empty_templates += 1
            continue
        if not raw_title and not raw_id and not (is_daily_series and raw_date_cell):
            skipped_empty_templates += 1
            continue

        views = raw_views or 0.0
        impressions = _parse_number(row.get(col_map.get("impressions", "")))
        ctr_pct = _parse_number(row.get(col_map.get("ctr_pct", "")))
        avg_view_pct = _parse_number(row.get(col_map.get("avg_view_pct", "")))
        duration_sec = _parse_duration_seconds(row.get(col_map.get("duration_sec", "")))
        avg_view_dur = _parse_duration_seconds(
            row.get(col_map.get("avg_view_duration_sec", ""))
        )
        watch_time_hours = _parse_number(row.get(col_map.get("watch_time_hours", "")))
        subscribers = _parse_number(row.get(col_map.get("subscribers", ""))) or 0.0
        shares = _parse_number(row.get(col_map.get("shares", "")))
        likes = _parse_number(row.get(col_map.get("likes", "")))
        comments = _parse_number(row.get(col_map.get("comments", "")))
        saves = _parse_number(row.get(col_map.get("saves", "")))
        reposts = _parse_number(row.get(col_map.get("reposts", "")))
        profile_views = _parse_number(row.get(col_map.get("profile_views", "")))

        # Infer retention percentage if avg_view_pct missing but duration + avg_view_dur exist
        if avg_view_pct is None and duration_sec and duration_sec > 0 and avg_view_dur is not None:
            avg_view_pct = round(min((avg_view_dur / duration_sec) * 100.0, 150.0), 2)

        date_info = _parse_date(raw_date_cell, default_year=inferred_year)

        # Optional date-window cleaning (e.g., 60 days ending on cut-off date)
        if cutoff_dt is not None and start_dt is not None and date_info["iso"]:
            try:
                pub_dt = datetime.strptime(date_info["iso"], "%Y-%m-%d")
                if pub_dt < start_dt or pub_dt > cutoff_dt:
                    days_diff = (cutoff_dt - pub_dt).days
                    excluded_rows.append(
                        {
                            "title": raw_title or raw_date_cell or f"Row {idx}",
                            "publish_date": date_info["iso"],
                            "views": int(round(views)),
                            "days_before_cutoff": days_diff,
                            "reason": (
                                f">{window_days} hari ({days_diff} hari sebelum cut-off)"
                                if pub_dt < start_dt
                                else f"Melewati tanggal cut-off ({cutoff_dt.strftime('%Y-%m-%d')})"
                            ),
                        }
                    )
                    continue
            except ValueError:
                pass

        raw_url = str(row.get(col_map.get("video_url", ""), "")).strip()
        if not raw_id and raw_url:
            m_tt_id = re.search(r"/video/(\d+)", raw_url)
            if m_tt_id:
                raw_id = m_tt_id.group(1)

        video_id = raw_id or f"{slug}_{len(videos) + 1:03d}"
        full_caption = raw_title
        if raw_title:
            title = _clean_display_title(raw_title) if len(raw_title) > 120 else raw_title
        elif is_daily_series:
            day_label = day_id_map.get(date_info["day_of_week"], date_info["day_of_week"])
            title = f"{platform} Harian — {date_info['iso'] or raw_date_cell} ({day_label})"
        else:
            title = f"Untitled ({video_id})"

        # Determine content format bucket
        if is_daily_series:
            format_type = f"{platform} Daily Overview"
        elif duration_sec is not None:
            if duration_sec <= 65:
                format_type = "Shorts (≤60s)"
            elif duration_sec <= 300:
                format_type = "Short Video (1–5m)"
            elif duration_sec <= 720:
                format_type = "Mid-Form (5–12m)"
            else:
                format_type = "Long-Form (>12m)"
        elif platform.lower() == "instagram":
            format_type = "Instagram Reels / Post"
        elif platform.lower() == "tiktok":
            format_type = "TikTok Video"
        else:
            format_type = "Unknown"

        videos.append(
            {
                "video_id": video_id,
                "ip_name": ip_name,
                "platform": platform,
                "title": title,
                "full_caption": full_caption if full_caption != title else "",
                "publish_date": date_info["iso"],
                "day_of_week": date_info["day_of_week"],
                "month": date_info["month"],
                "duration_sec": round(duration_sec, 1) if duration_sec is not None else None,
                "format_type": format_type,
                "views": int(round(views)),
                "impressions": int(round(impressions)) if impressions is not None else None,
                "ctr_pct": round(ctr_pct, 2) if ctr_pct is not None else None,
                "avg_view_pct": round(avg_view_pct, 2) if avg_view_pct is not None else None,
                "avg_view_duration_sec": round(avg_view_dur, 1) if avg_view_dur is not None else None,
                "watch_time_hours": round(watch_time_hours, 2) if watch_time_hours is not None else None,
                "subscribers": int(round(subscribers)),
                "shares": int(round(shares)) if shares is not None else None,
                "likes": int(round(likes)) if likes is not None else None,
                "comments": int(round(comments)) if comments is not None else None,
                "saves": int(round(saves)) if saves is not None else None,
                "reposts": int(round(reposts)) if reposts is not None else None,
                "profile_views": int(round(profile_views)) if profile_views is not None else None,
                "youtube_url": (
                    raw_url
                    if raw_url
                    else f"https://www.youtube.com/watch?v={video_id}"
                    if platform.lower() == "youtube" and len(video_id) == 11 and " " not in video_id
                    else ""
                ),
            }
        )

    desired = (
        ["shares", "likes", "comments", "reposts", "saves"]
        if platform.lower() in {"instagram", "tiktok"}
        else ["impressions", "ctr_pct", "avg_view_pct", "shares", "likes", "comments", "saves"]
    )
    missing_metrics = [m for m in desired if m not in col_map]

    if skipped_total:
        warnings.append("Baris ringkasan 'Total' otomatis dilewati agar tidak bias.")
    if skipped_empty_templates:
        warnings.append(f"{skipped_empty_templates} baris kosong/template otomatis dibersihkan.")
    if excluded_rows and cutoff_dt and start_dt:
        warnings.append(
            f"Filter {window_days} hari (cut-off {cutoff_dt.strftime('%Y-%m-%d')}, rentang {start_dt.strftime('%Y-%m-%d')} s/d {cutoff_dt.strftime('%Y-%m-%d')}): "
            f"{len(excluded_rows)} konten di luar periode dibersihkan, {len(videos)} konten valid dipertahankan."
        )

    return {
        "ip_name": ip_name,
        "platform": platform,
        "cutoff_date": cutoff_dt.strftime("%Y-%m-%d") if cutoff_dt else None,
        "window_days": int(window_days) if (cutoff_dt and window_days) else None,
        "videos": videos,
        "detected_columns": col_map,
        "missing_metrics": missing_metrics,
        "excluded_rows": excluded_rows,
        "warnings": warnings,
    }


def export_cleaned_social_csv(videos: list[dict[str, Any]]) -> str:
    """Export cleaned manual social media records to a standardized UTF-8 CSV (with BOM)."""
    fieldnames = [
        "No",
        "Platform",
        "IP Account",
        "Subjek Konten",
        "Tanggal Upload",
        "Views",
        "Profile Views",
        "Likes",
        "Comments",
        "Repost",
        "Share",
        "Saves",
        "Follows",
    ]
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for i, v in enumerate(videos, start=1):
        writer.writerow(
            {
                "No": i,
                "Platform": v.get("platform", ""),
                "IP Account": v.get("ip_name", ""),
                "Subjek Konten": v.get("title", ""),
                "Tanggal Upload": v.get("publish_date", ""),
                "Views": v.get("views", 0),
                "Profile Views": v.get("profile_views") if v.get("profile_views") is not None else "",
                "Likes": v.get("likes") if v.get("likes") is not None else 0,
                "Comments": v.get("comments") if v.get("comments") is not None else 0,
                "Repost": v.get("reposts") if v.get("reposts") is not None else 0,
                "Share": v.get("shares") if v.get("shares") is not None else 0,
                "Saves": v.get("saves") if v.get("saves") is not None else "",
                "Follows": v.get("subscribers", 0),
            }
        )
    return buf.getvalue()
