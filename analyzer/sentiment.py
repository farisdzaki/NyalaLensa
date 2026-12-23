"""Bilingual (Indonesian + English) Comment Sentiment, Theme & AI Executive Summary Engine."""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.error
import urllib.request
from collections import Counter
from typing import Any

from .http_utils import https_json_request


POSITIVE_WORDS = {
    # Indonesian & slang
    "keren", "bagus", "mantap", "mantul", "gokil", "seru", "suka", "banget",
    "terbaik", "best", "lucu", "ngakak", "kocak", "inspiratif", "bermanfaat",
    "relate", "relatable", "baper", "merinding", "pecah", "juara", "kreatif",
    "rapi", "niat", "estetik", "gemes", "gemoy", "lanjut", "ditunggu", "semangat",
    "sukses", "terharu", "menarik", "edukatif", "daging", "insightful", "paham",
    "jelas", "enak", "nyaman", "nagih", "favorit", "cinta", "sayang", "salut",
    "respect", "hebat", "luar biasa", "top", "recommended", "worth", "kerennn",
    "baguss", "mantapp", "sumpah keren", "auto subscribe", "auto share",
    # English
    "great", "awesome", "amazing", "love", "loved", "good", "nice", "fire",
    "brilliant", "helpful", "underrated", "masterpiece", "genius", "cool",
    "funny", "epic", "insane", "solid", "clean", "perfect", "subscribe", "subscribed",
}

NEGATIVE_WORDS = {
    # Indonesian & slang
    "jelek", "bosan", "bosen", "membosankan", "garing", "cringe", "aneh",
    "kurang", "kecewa", "parah", "buruk", "jelekk", "lebay", "alay", "ribet",
    "bingung", "pusing", "berisik", "kecil", "pelan", "kepanjangan", "kelamaan",
    "lama", "lambat", "clickbait", "bohong", "hoax", "sampah", "unsub",
    "unsubscribe", "skip", "ngantuk", "monoton", "berantakan", "buram", "blur",
    "lag", "patah", "salah", "keliru", "kurang jelas", "terlalu cepat", "maksa",
    "males", "malas", "rugi", "buang waktu", "ga jelas", "gak jelas", "tidak jelas",
    # English
    "bad", "boring", "worst", "hate", "hated", "terrible", "awful", "trash",
    "annoying", "confusing", "slow", "loud", "quiet", "disappointed", "disappointing",
    "mid", "overrated", "fake", "waste", "stupid", "ugly",
}

NEGATIONS = {"tidak", "gak", "ga", "nggak", "enggak", "bukan", "kurang", "not", "never", "no", "dont", "don't"}

REQUEST_PATTERNS = [
    re.compile(r"\b(lanjut|part\s*\d+|eps\s*\d+|episode\s*\d+|request|req|coba\s+bahas|bikinin|buatkan|bikin\s+tentang|bahas\s+dong|tolong\s+bahas|next\s+bahas|collab\s+sama|kolab)\b", re.IGNORECASE),
    re.compile(r"\b(please\s+make|part\s+2|do\s+a\s+video|can\s+you\s+cover|next\s+episode)\b", re.IGNORECASE),
]

PAIN_POINT_PATTERNS = [
    re.compile(r"\b(audio|suara|mic|bgm|musik|berisik|kecil|pelan)\b", re.IGNORECASE),
    re.compile(r"\b(kepanjangan|kelamaan|bertele|lama\s+banget|intro\s+lama|langsung\s+ke\s+inti)\b", re.IGNORECASE),
    re.compile(r"\b(terlalu\s+cepat|kecepetan|kurang\s+jelas|bingung|subtitle|sub\s+indo|teks)\b", re.IGNORECASE),
    re.compile(r"\b(clickbait|judul\s+beda|tidak\s+sesuai|gak\s+sesuai)\b", re.IGNORECASE),
]

STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "untuk", "dengan", "pada",
    "adalah", "juga", "sudah", "saya", "aku", "kamu", "kita", "mereka", "nya",
    "ada", "bisa", "kalau", "kalo", "tapi", "sama", "aja", "saja", "banget",
    "bgt", "dong", "deh", "sih", "nih", "kok", "kan", "ya", "yah", "yg", "dg",
    "ga", "gak", "tidak", "lagi", "mau", "jadi", "buat", "lebih", "sangat",
    "video", "konten", "kak", "bang", "min", "the", "and", "for", "this", "that",
    "with", "are", "was", "have", "you", "your", "from", "just", "very", "really",
    "what", "about", "like", "all", "can", "will", "one", "out", "too", "but",
}


def score_comment(text: str) -> dict[str, Any]:
    """Score a single comment for sentiment, fan requests, and production pain points."""
    cleaned = (text or "").strip()
    lower = cleaned.lower()
    tokens = re.findall(r"[a-zA-Z0-9']+", lower)

    pos_hits = 0.0
    neg_hits = 0.0

    # Phrase checks first
    for phrase in ("auto subscribe", "auto share", "sumpah keren", "luar biasa"):
        if phrase in lower:
            pos_hits += 1.5
    for phrase in ("ga jelas", "gak jelas", "tidak jelas", "buang waktu", "kurang jelas", "terlalu cepat"):
        if phrase in lower:
            neg_hits += 1.5

    for idx, tok in enumerate(tokens):
        prev_neg = idx > 0 and tokens[idx - 1] in NEGATIONS
        if tok in POSITIVE_WORDS:
            if prev_neg:
                neg_hits += 1.0
            else:
                pos_hits += 1.0
        elif tok in NEGATIVE_WORDS:
            if prev_neg:
                pos_hits += 0.5
            else:
                neg_hits += 1.0

    # Emoji boosts
    pos_emojis = len(re.findall(r"[🔥❤️😍😂👏🙌✨💯👍🥰🤩]", cleaned))
    neg_emojis = len(re.findall(r"[😡🤬👎💩😒🙄😴💔]", cleaned))
    pos_hits += pos_emojis * 0.7
    neg_hits += neg_emojis * 0.9

    score = round(pos_hits - neg_hits, 2)
    if score >= 0.7:
        label = "Positif"
    elif score <= -0.7:
        label = "Negatif"
    else:
        label = "Netral"

    is_request = any(p.search(cleaned) for p in REQUEST_PATTERNS)
    is_pain_point = any(p.search(cleaned) for p in PAIN_POINT_PATTERNS)

    return {
        "sentiment": label,
        "score": score,
        "is_request": is_request,
        "is_pain_point": is_pain_point,
    }


def analyze_comments(comments: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze a batch of comments for sentiment distribution, top themes, fan requests & pain points."""
    if not comments:
        return {
            "total_comments": 0,
            "counts": {"Positif": 0, "Netral": 0, "Negatif": 0},
            "percentages": {"Positif": 0.0, "Netral": 0.0, "Negatif": 0.0},
            "net_sentiment_score": 0.0,
            "top_keywords": [],
            "audience_requests": [],
            "pain_points": [],
            "top_positive": [],
            "top_negative": [],
            "comments": [],
            "summary_bullets": [],
        }

    counts = {"Positif": 0, "Netral": 0, "Negatif": 0}
    keyword_counter: Counter[str] = Counter()
    requests_list: list[dict[str, Any]] = []
    pain_list: list[dict[str, Any]] = []
    scored_comments: list[dict[str, Any]] = []

    for c in comments:
        text = str(c.get("text") or "").strip()
        if not text:
            continue
        res = score_comment(text)
        counts[res["sentiment"]] += 1

        tokens = re.findall(r"[a-zA-Z]{3,}", text.lower())
        for tok in tokens:
            if tok not in STOPWORDS:
                keyword_counter[tok] += 1

        enriched = {
            "video_id": c.get("video_id", ""),
            "video_title": c.get("video_title", ""),
            "ip_name": c.get("ip_name", ""),
            "author": c.get("author", "Audience"),
            "likes": int(c.get("likes") or 0),
            "published_at": c.get("published_at", ""),
            "text": text,
            **res,
        }
        scored_comments.append(enriched)
        if res["is_request"]:
            requests_list.append(enriched)
        if res["is_pain_point"] or res["sentiment"] == "Negatif":
            if res["is_pain_point"]:
                pain_list.append(enriched)

    total = len(scored_comments)
    if total == 0:
        return analyze_comments([])

    percentages = {k: round((v / total) * 100, 1) for k, v in counts.items()}
    net_sentiment = round(((counts["Positif"] - counts["Negatif"]) / total) * 100, 1)

    requests_list.sort(key=lambda x: x["likes"], reverse=True)
    pain_list.sort(key=lambda x: (x["score"], -x["likes"]))

    top_positive = sorted(
        [x for x in scored_comments if x["sentiment"] == "Positif"],
        key=lambda x: (x["likes"], x["score"]),
        reverse=True,
    )[:5]
    top_negative = sorted(
        [x for x in scored_comments if x["sentiment"] == "Negatif"],
        key=lambda x: (x["likes"], -x["score"]),
        reverse=True,
    )[:5]

    top_keywords = [{"word": w, "count": cnt} for w, cnt in keyword_counter.most_common(12)]

    summary_bullets = [
        f"Sentimen dominan: {percentages['Positif']}% Positif, {percentages['Netral']}% Netral, {percentages['Negatif']}% Negatif (Net Sentiment Score: {'+' if net_sentiment >= 0 else ''}{net_sentiment}).",
        f"Terdeteksi {len(requests_list)} komentar berisi permintaan konten / ide sekuel dari audiens (sinyal kuat retensi komunitas IP).",
        f"Terdeteksi {len(pain_list)} komentar terkait kendala teknis/pacing (audio, durasi, kejelasan, atau ekspektasi judul).",
    ]
    if top_keywords:
        top5_words = ", ".join(k["word"] for k in top_keywords[:5])
        summary_bullets.append(f"Kata kunci paling sering dibahas audiens: {top5_words}.")

    return {
        "total_comments": total,
        "counts": counts,
        "percentages": percentages,
        "net_sentiment_score": net_sentiment,
        "top_keywords": top_keywords,
        "audience_requests": requests_list[:15],
        "pain_points": pain_list[:15],
        "top_positive": top_positive,
        "top_negative": top_negative,
        "comments": scored_comments,
        "summary_bullets": summary_bullets,
    }


def export_sentiment_csv(scored_comments: list[dict[str, Any]]) -> str:
    fieldnames = [
        "ip_name",
        "video_id",
        "video_title",
        "author",
        "likes",
        "sentiment",
        "score",
        "is_request",
        "is_pain_point",
        "text",
    ]
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in scored_comments:
        writer.writerow(row)
    return buf.getvalue()


def generate_ai_executive_summary(
    portfolio_analysis: dict[str, Any],
    sentiment_analysis: dict[str, Any] | None,
    competitor_analysis: dict[str, Any] | None,
    provider: str,
    api_key: str,
    model: str = "",
    retention_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Optional deep AI synthesis via Gemini or OpenAI API (uses stdlib urllib, zero extra deps)."""
    if not api_key or not api_key.strip():
        return {"ok": False, "error": "API Key AI belum diisi."}

    # Compact structured context to keep token usage fast & focused
    compact_payload = {
        "portfolio_summary": portfolio_analysis.get("summary", {}),
        "ip_comparison": portfolio_analysis.get("ip_comparison", []),
        "what_works": portfolio_analysis.get("what_works", []),
        "what_doesnt": portfolio_analysis.get("what_doesnt", []),
        "hook_analysis": portfolio_analysis.get("hook_analysis", []),
        "duration_analysis": portfolio_analysis.get("duration_analysis", []),
        "top_5_videos": [
            {
                "ip": v["ip_name"],
                "title": v["title"],
                "views": v["views"],
                "outlier": v["outlier_score"],
                "ctr": v["ctr_pct"],
                "retention": v["avg_view_pct"],
                "shares": v["shares"],
                "quadrant": v["diagnostic_quadrant"],
            }
            for v in (portfolio_analysis.get("videos") or [])[:5]
        ],
        "bottom_5_videos": [
            {
                "ip": v["ip_name"],
                "title": v["title"],
                "views": v["views"],
                "outlier": v["outlier_score"],
                "ctr": v["ctr_pct"],
                "retention": v["avg_view_pct"],
                "quadrant": v["diagnostic_quadrant"],
            }
            for v in (portfolio_analysis.get("videos") or [])[-5:]
        ],
        "sentiment_summary": {
            "counts": (sentiment_analysis or {}).get("counts"),
            "percentages": (sentiment_analysis or {}).get("percentages"),
            "sample_requests": [r["text"] for r in ((sentiment_analysis or {}).get("audience_requests") or [])[:5]],
            "sample_pain_points": [p["text"] for p in ((sentiment_analysis or {}).get("pain_points") or [])[:5]],
        }
        if sentiment_analysis and sentiment_analysis.get("total_comments", 0) > 0
        else None,
        "competitor_outliers": [
            {
                "channel": v.get("channel_title"),
                "title": v.get("title"),
                "views": v.get("views"),
                "outlier": v.get("outlier_score"),
            }
            for v in ((competitor_analysis or {}).get("top_outliers") or [])[:5]
        ]
        if competitor_analysis
        else None,
        "retention_lab": {
            "summary": (retention_analysis or {}).get("summary"),
            "what_works": (retention_analysis or {}).get("what_works"),
            "what_doesnt": (retention_analysis or {}).get("what_doesnt"),
            "videos": [
                {
                    "title": v.get("title"),
                    "ip": v.get("ip_name"),
                    "starts": v.get("estimated_starts"),
                    "avg_ret": v.get("avg_retention_pct"),
                    "hook_10": v.get("ret_at_10"),
                    "mid_50": v.get("ret_at_50"),
                    "end_95": v.get("ret_at_95"),
                    "vs_yt": v.get("avg_vs_youtube_pct"),
                    "drop_pos": v.get("biggest_drop_pos"),
                    "drop_delta": v.get("biggest_drop_delta"),
                    "sub_ret": v.get("subscribed_avg_ret"),
                    "nonsub_ret": v.get("non_subscribed_avg_ret"),
                    "diagnosis": v.get("retention_diagnosis"),
                }
                for v in ((retention_analysis or {}).get("videos") or [])[:15]
            ],
        }
        if retention_analysis and retention_analysis.get("total_videos", 0) > 0
        else None,
    }

    prompt = (
        "Kamu adalah Senior Intellectual Property (IP) Development & Content Growth Strategist.\n"
        "Berdasarkan data analitik YouTube dua akun IP perusahaan (dan sentimen komentar / benchmark kompetitor jika ada) di bawah ini, "
        "buatkan **Executive Brief** berbahasa Indonesia yang tajam, berbasis angka, dan siap dipresentasikan ke atasan/direktur:\n\n"
        "Format keluaran wajib (Markdown rapi):\n"
        "1. **Ringkasan Eksekutif (3 Poin Kunci)** — gambaran cepat kesehatan kedua IP.\n"
        "2. **What Works (Formula Pemenang)** — pola hook, format/durasi, dan topik yang terbukti memicu views, retensi, dan shares.\n"
        "3. **What Doesn't Work (Kebocoran & Hambatan)** — pola konten gagal, gap CTR vs Retensi, dan keluhan audiens.\n"
        "4. **Quick Wins 7 Hari ke Depan** — video mana yang harus di-repackage (judul/thumbnail) dan sekuel apa yang harus segera diproduksi.\n"
        "5. **5 Ide Konsep Konten & Hook Berikutnya** — lengkap dengan ide judul, target IP, durasi ideal, dan alasan berbasis data.\n\n"
        f"DATA:\n{json.dumps(compact_payload, ensure_ascii=False)}"
    )

    try:
        if provider.lower() == "openai":
            chosen_model = model.strip() or "gpt-4o-mini"
            url = "https://api.openai.com/v1/chat/completions"
            data = https_json_request(
                url,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key.strip()}",
                },
                json_body={
                    "model": chosen_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.4,
                },
                timeout=45,
            )
            text = data["choices"][0]["message"]["content"]
            return {"ok": True, "provider": "OpenAI", "model": chosen_model, "report_markdown": text}

        # Default: Gemini API
        chosen_model = model.strip() or "gemini-2.5-flash"
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{chosen_model}:generateContent?key={api_key.strip()}"
        )
        data = https_json_request(
            url,
            method="POST",
            headers={"Content-Type": "application/json"},
            json_body={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.4},
            },
            timeout=45,
        )
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return {"ok": True, "provider": "Gemini", "model": chosen_model, "report_markdown": text}

    except Exception as e:
        return {"ok": False, "error": str(e)}
