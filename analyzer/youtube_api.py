"""YouTube Data API v3 connector (API Key only, no OAuth needed) for comments & similar channels."""

from __future__ import annotations

import csv
import io
import json
import re
import statistics
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .diagnostics import _detect_hooks, HOOK_PATTERNS
from .http_utils import https_json_request


YT_API_BASE = "https://www.googleapis.com/youtube/v3"


def _yt_get(endpoint: str, params: dict[str, Any], api_key: str) -> dict[str, Any]:
    q = dict(params)
    q["key"] = api_key.strip()
    url = f"{YT_API_BASE}/{endpoint}?{urllib.parse.urlencode(q)}"
    try:
        return https_json_request(url, method="GET", headers={"Accept": "application/json"}, timeout=20)
    except RuntimeError as e:
        raise RuntimeError(f"YouTube API Error: {e}") from e


def _parse_iso_duration(iso_str: str) -> int:
    """Parse ISO 8601 duration like PT12M34S into seconds."""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_str or "")
    if not m:
        return 0
    h = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + mins * 60 + s


def fetch_video_comments(
    api_key: str,
    videos: list[dict[str, Any]],
    max_per_video: int = 25,
    max_videos: int = 8,
) -> dict[str, Any]:
    """Fetch top relevant comments from own YouTube videos (using video_id from Studio CSV)."""
    valid = [
        v for v in videos
        if v.get("video_id") and len(str(v["video_id"])) == 11 and " " not in str(v["video_id"])
    ][:max_videos]

    if not valid:
        return {
            "comments": [],
            "warnings": [
                "Tidak ditemukan Video ID YouTube valid (11 karakter) dari CSV. Pastikan kolom 'Content' / 'Konten' ikut diekspor."
            ],
        }

    collected: list[dict[str, Any]] = []
    warnings: list[str] = []

    for v in valid:
        vid = v["video_id"]
        try:
            data = _yt_get(
                "commentThreads",
                {
                    "part": "snippet",
                    "videoId": vid,
                    "maxResults": min(max_per_video, 100),
                    "order": "relevance",
                    "textFormat": "plainText",
                },
                api_key,
            )
            for item in data.get("items", []):
                top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                collected.append(
                    {
                        "video_id": vid,
                        "video_title": v.get("title", vid),
                        "ip_name": v.get("ip_name", ""),
                        "author": top.get("authorDisplayName", "Audience"),
                        "likes": int(top.get("likeCount", 0)),
                        "published_at": (top.get("publishedAt") or "")[:10],
                        "text": top.get("textDisplay", ""),
                    }
                )
        except RuntimeError as exc:
            warnings.append(f"Gagal ambil komentar '{v.get('title', vid)}': {exc}")

    return {"comments": collected, "warnings": warnings}


def _resolve_channel(api_key: str, raw_input: str) -> dict[str, Any]:
    """Resolve a YouTube @handle, channel URL, or UC... channel ID into channel metadata."""
    target = raw_input.strip().rstrip("/")
    handle = None
    channel_id = None

    if "youtube.com/" in target or "youtu.be/" in target:
        m_handle = re.search(r"/@([^/?#]+)", target)
        m_cid = re.search(r"/channel/(UC[a-zA-Z0-9_-]{20,})", target)
        if m_handle:
            handle = m_handle.group(1)
        elif m_cid:
            channel_id = m_cid.group(1)
        else:
            # Fallback search by last path segment
            handle = target.split("/")[-1].lstrip("@")
    elif target.startswith("UC") and len(target) >= 20:
        channel_id = target
    else:
        handle = target.lstrip("@")

    if channel_id:
        data = _yt_get(
            "channels",
            {"part": "snippet,statistics,contentDetails", "id": channel_id},
            api_key,
        )
    else:
        data = _yt_get(
            "channels",
            {"part": "snippet,statistics,contentDetails", "forHandle": handle},
            api_key,
        )
        if not data.get("items"):
            # Fallback to search endpoint if handle doesn't match directly
            search_res = _yt_get(
                "search",
                {"part": "snippet", "q": raw_input, "type": "channel", "maxResults": 1},
                api_key,
            )
            items = search_res.get("items", [])
            if not items:
                raise RuntimeError(f"Kanal '{raw_input}' tidak ditemukan.")
            found_id = items[0]["snippet"]["channelId"]
            data = _yt_get(
                "channels",
                {"part": "snippet,statistics,contentDetails", "id": found_id},
                api_key,
            )

    items = data.get("items", [])
    if not items:
        raise RuntimeError(f"Kanal '{raw_input}' tidak ditemukan.")
    ch = items[0]
    stats = ch.get("statistics", {})
    return {
        "channel_id": ch["id"],
        "channel_title": ch["snippet"]["title"],
        "custom_url": ch["snippet"].get("customUrl", ""),
        "subscribers": int(stats.get("subscriberCount", 0)),
        "total_views": int(stats.get("viewCount", 0)),
        "video_count": int(stats.get("videoCount", 0)),
        "uploads_playlist": ch["contentDetails"]["relatedPlaylists"]["uploads"],
    }


def fetch_competitor_channels(
    api_key: str,
    channel_inputs: list[str],
    max_videos_per_channel: int = 20,
) -> dict[str, Any]:
    """Fetch recent videos from similar/competitor YouTube channels & discover viral outliers."""
    channels_summary: list[dict[str, Any]] = []
    all_videos: list[dict[str, Any]] = []
    warnings: list[str] = []

    for raw in channel_inputs:
        raw = raw.strip()
        if not raw:
            continue
        try:
            ch = _resolve_channel(api_key, raw)
            pl = _yt_get(
                "playlistItems",
                {
                    "part": "contentDetails",
                    "playlistId": ch["uploads_playlist"],
                    "maxResults": min(max_videos_per_channel, 50),
                },
                api_key,
            )
            video_ids = [
                item["contentDetails"]["videoId"]
                for item in pl.get("items", [])
                if item.get("contentDetails", {}).get("videoId")
            ]
            if not video_ids:
                warnings.append(f"Kanal {ch['channel_title']} tidak memiliki video publik.")
                continue

            vdata = _yt_get(
                "videos",
                {
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(video_ids),
                },
                api_key,
            )

            ch_videos: list[dict[str, Any]] = []
            for item in vdata.get("items", []):
                snip = item.get("snippet", {})
                st = item.get("statistics", {})
                cd = item.get("contentDetails", {})
                views = int(st.get("viewCount", 0))
                likes = int(st.get("likeCount", 0))
                comments = int(st.get("commentCount", 0))
                dur_sec = _parse_iso_duration(cd.get("duration", ""))
                eng_rate = round(((likes + comments) / views) * 100, 2) if views > 0 else 0.0
                fmt = (
                    "Shorts (≤60s)"
                    if dur_sec <= 65
                    else "Short Video (1–5m)"
                    if dur_sec <= 300
                    else "Mid-Form (5–12m)"
                    if dur_sec <= 720
                    else "Long-Form (>12m)"
                )
                ch_videos.append(
                    {
                        "video_id": item["id"],
                        "channel_title": ch["channel_title"],
                        "channel_subscribers": ch["subscribers"],
                        "title": snip.get("title", ""),
                        "publish_date": (snip.get("publishedAt") or "")[:10],
                        "duration_sec": dur_sec,
                        "format_type": fmt,
                        "views": views,
                        "likes": likes,
                        "comments": comments,
                        "engagement_rate_pct": eng_rate,
                        "views_per_sub_ratio": round(views / max(ch["subscribers"], 1), 2),
                        "detected_hooks": _detect_hooks(snip.get("title", "")),
                        "youtube_url": f"https://www.youtube.com/watch?v={item['id']}",
                    }
                )

            median_views = max(statistics.median([v["views"] for v in ch_videos]), 1)
            for v in ch_videos:
                v["outlier_score"] = round(v["views"] / median_views, 2)

            ch["median_views"] = round(median_views)
            ch["avg_engagement_pct"] = round(
                statistics.mean([v["engagement_rate_pct"] for v in ch_videos]), 2
            )
            ch["top_outlier_video"] = max(ch_videos, key=lambda x: x["outlier_score"])["title"]
            ch["top_outlier_score"] = max(v["outlier_score"] for v in ch_videos)
            channels_summary.append(ch)
            all_videos.extend(ch_videos)
        except Exception as exc:
            warnings.append(f"Gagal memproses '{raw}': {exc}")

    return summarize_competitor_videos(channels_summary, all_videos, warnings)


def summarize_competitor_videos(
    channels_summary: list[dict[str, Any]],
    all_videos: list[dict[str, Any]],
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Build viral outlier & hook pattern summary across similar/competitor channels."""
    all_videos_sorted = sorted(
        all_videos, key=lambda x: (x.get("outlier_score", 0), x.get("views", 0)), reverse=True
    )
    outliers = [v for v in all_videos_sorted if v.get("outlier_score", 0) >= 1.8]

    # Hook patterns found in competitor outliers
    hook_counts = []
    for p in HOOK_PATTERNS:
        matched = [v for v in outliers if p["id"] in (v.get("detected_hooks") or [])]
        if matched:
            hook_counts.append(
                {
                    "id": p["id"],
                    "label": p["label"],
                    "outlier_hits": len(matched),
                    "avg_outlier": round(statistics.mean([m["outlier_score"] for m in matched]), 2),
                    "example": matched[0]["title"],
                }
            )
    hook_counts.sort(key=lambda h: (h["outlier_hits"], h["avg_outlier"]), reverse=True)

    return {
        "channels": channels_summary,
        "total_videos_scanned": len(all_videos_sorted),
        "outlier_count": len(outliers),
        "top_outliers": all_videos_sorted[:15],
        "all_videos": all_videos_sorted,
        "winning_hook_patterns": hook_counts,
        "warnings": warnings or [],
    }


def export_competitor_csv(videos: list[dict[str, Any]]) -> str:
    fieldnames = [
        "channel_title",
        "channel_subscribers",
        "video_id",
        "title",
        "publish_date",
        "format_type",
        "duration_sec",
        "views",
        "outlier_score",
        "views_per_sub_ratio",
        "likes",
        "comments",
        "engagement_rate_pct",
        "detected_hooks",
        "youtube_url",
    ]
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for v in videos:
        row = dict(v)
        row["detected_hooks"] = "; ".join(v.get("detected_hooks") or [])
        writer.writerow(row)
    return buf.getvalue()
