"""Realistic 2-IP YouTube Studio CSV, Comment Sentiment, and Competitor Sample Datasets."""

from __future__ import annotations

from typing import Any

from .youtube_api import summarize_competitor_videos
from .diagnostics import _detect_hooks


SAMPLE_IP1_CSV = """Content,Video title,Video publish time,Duration,Views,Watch time (hours),Subscribers,Impressions,Impressions click-through rate (%),Average percentage viewed (%),Average view duration,Shares,Likes,Comments added,Videos added to playlists
Total,,, ,482500,26410.5,6420,5120000,6.8,54.2,0:03:17,9840,28410,2480,4120
dQw1IP10001,Kenapa Karakter Utama Kita Gagal di Eps 1? Bedah Lore Rahasia!,"Oct 14, 2026",482,92400,5840.2,1580,820000,9.4,68.5,0:05:30,2640,6820,540,1120
dQw1IP10002,3 Rahasia Di Balik Layar Animasi IP Kami yang Jarang Orang Tahu,"Oct 18, 2026",54,84100,1190.4,1290,710000,8.9,92.4,0:00:50,2180,6120,410,890
dQw1IP10003,POV: Kamu Masuk ke Dunia IP Kami di Hari Pertama (Eps 2),"Oct 22, 2026",58,76500,1120.8,1040,690000,8.2,88.1,0:00:51,1850,5340,390,740
dQw1IP10004,5 Detail Tersembunyi di Trailer Baru yang Bikin Fans Kaget!,"Oct 26, 2026",415,58200,3210.5,820,610000,7.6,64.2,0:04:26,1120,3420,285,510
dQw1IP10005,Hero A VS Villain B: Siapa Lebih Kuat Menurut Lore Resmi?,"Oct 30, 2026",510,49800,2950.1,640,560000,8.8,44.1,0:03:45,680,2410,320,310
dQw1IP10006,Kisah Awal Terbentuknya Tim Kreatif Kami (Mini Dokumenter),"Nov 03, 2026",785,29400,2680.4,410,390000,4.6,67.8,0:08:52,520,1890,195,280
dQw1IP10007,Cara Kami Mendesain Karakter Ikonik dalam 10 Menit (Breakdown),"Nov 07, 2026",620,27600,2140.2,310,410000,4.3,63.5,0:06:34,430,1540,142,210
dQw1IP10008,Q&A Bulanan Bersama Voice Actor & Tim Produksi,"Nov 11, 2026",1120,14200,980.0,95,290000,3.8,32.4,0:06:03,85,480,78,42
dQw1IP10009,Update Jadwal Event & Merchandise Bulan November,"Nov 15, 2026",210,11800,340.5,45,250000,3.4,35.8,0:01:15,62,310,44,18
dQw1IP10010,Jangan Tonton Ini Sebelum Selesai Eps 3! Plot Twist Gila,"Nov 19, 2026",385,38500,1420.6,190,390000,9.1,36.2,0:02:19,273,1080,176,90
"""

SAMPLE_IP2_CSV = """Content,Video title,Video publish time,Duration,Views,Watch time (hours),Subscribers,Impressions,Impressions click-through rate (%),Average percentage viewed (%),Average view duration,Shares,Likes,Comments added,Videos added to playlists
Total,,, ,318900,14820.0,4280,3540000,6.2,58.4,0:02:47,7420,19840,1820,2950
dQw2IP20001,7 Fakta Lucu Karakter Maskot yang Relate Sama Hidupmu!,"Oct 15, 2026",52,71200,980.5,1120,640000,8.7,94.6,0:00:49,2450,5640,420,860
dQw2IP20002,POV: Ketika Maskot Kita Kerja Lembur di Kantor (Part 1),"Oct 19, 2026",56,64800,910.2,940,590000,8.1,91.2,0:00:51,1980,4890,365,710
dQw2IP20003,Kenapa Anak Muda Suka Banget Sama Desain Karakter Retro?,"Oct 24, 2026",440,48600,2720.4,710,510000,7.4,65.4,0:04:48,1090,3120,290,480
dQw2IP20004,Cara Bikin Merch & Sticker IP yang Laku Keras (Tips Kreatif),"Oct 28, 2026",530,36400,2210.8,540,420000,5.1,68.2,0:06:01,720,2180,215,390
dQw2IP20005,Challenge Gambar Karakter dalam 30 Detik VS 10 Menit!,"Nov 01, 2026",495,33200,1980.0,430,450000,7.9,46.8,0:03:52,510,1750,198,210
dQw2IP20006,Cerita Di Balik Warna & Kepribadian Maskot Utama Kami,"Nov 06, 2026",640,22900,1840.2,260,340000,4.2,69.5,0:07:25,380,1240,132,190
dQw2IP20007,Recap Booth Event Akhir Pekan Kemarin (Vlog Singkat),"Nov 10, 2026",340,14800,620.4,110,240000,4.8,41.2,0:02:20,120,490,82,52
dQw2IP20008,Unboxing Koleksi Edisi Terbatas Musim Gugur,"Nov 14, 2026",690,15200,780.1,95,210000,3.9,38.4,0:04:25,95,320,66,38
dQw2IP20009,Teaser Pengumuman Proyek Baru 2027,"Nov 18, 2026",95,11800,210.4,75,140000,8.4,34.0,0:00:32,75,210,52,20
"""

SAMPLE_COMMENTS: list[dict[str, Any]] = [
    {"ip_name": "IP Utama (Story & Lore)", "video_id": "dQw1IP10001", "video_title": "Kenapa Karakter Utama Kita Gagal di Eps 1? Bedah Lore Rahasia!", "author": "Raka Pratama", "likes": 148, "published_at": "2026-10-15", "text": "Sumpah keren banget bedah lore-nya! Baru sadar ada detail tersembunyi di menit 2. Tolong lanjut part 2 bahas masa lalu villain-nya dong! 🔥"},
    {"ip_name": "IP Utama (Story & Lore)", "video_id": "dQw1IP10001", "video_title": "Kenapa Karakter Utama Kita Gagal di Eps 1? Bedah Lore Rahasia!", "author": "Nadia K.", "likes": 94, "published_at": "2026-10-15", "text": "Auto subscribe & share ke grup discord! Storytelling-nya rapi banget dan bikin merinding."},
    {"ip_name": "IP Utama (Story & Lore)", "video_id": "dQw1IP10002", "video_title": "3 Rahasia Di Balik Layar Animasi IP Kami yang Jarang Orang Tahu", "author": "Dimas Studio", "likes": 76, "published_at": "2026-10-19", "text": "Gokil, format 1 menit kayak gini daging banget dan enak ditonton ulang. Request bahas proses dubbing-nya next episode!"},
    {"ip_name": "IP Utama (Story & Lore)", "video_id": "dQw1IP10010", "video_title": "Jangan Tonton Ini Sebelum Selesai Eps 3! Plot Twist Gila", "author": "Fajar W.", "likes": 52, "published_at": "2026-11-20", "text": "Judulnya agak clickbait sih, intro kelamaan 1 menit baru masuk inti jadi agak bosen di awal."},
    {"ip_name": "IP Utama (Story & Lore)", "video_id": "dQw1IP10008", "video_title": "Q&A Bulanan Bersama Voice Actor & Tim Produksi", "author": "Siti A.", "likes": 38, "published_at": "2026-11-12", "text": "Suka sama interaksinya, tapi suara mic-nya agak kecil dan berisik di bagian tengah, tolong perbaiki audio next video ya min."},
    {"ip_name": "IP Utama (Story & Lore)", "video_id": "dQw1IP10006", "video_title": "Kisah Awal Terbentuknya Tim Kreatif Kami (Mini Dokumenter)", "author": "Budi Santoso", "likes": 64, "published_at": "2026-11-04", "text": "Dokumenternya inspiratif banget, jujur hampir kelewat karena thumbnail-nya kurang mencolok, padahal isinya masterpiece!"},
    {"ip_name": "IP Kedua (Maskot & Lifestyle)", "video_id": "dQw2IP20001", "video_title": "7 Fakta Lucu Karakter Maskot yang Relate Sama Hidupmu!", "author": "Caca M.", "likes": 182, "published_at": "2026-10-16", "text": "Ngakak relate banget sama nomor 4 😂 gemes parah maskotnya! Bikin part 2 versi anak kuliahan dong min!"},
    {"ip_name": "IP Kedua (Maskot & Lifestyle)", "video_id": "dQw2IP20002", "video_title": "POV: Ketika Maskot Kita Kerja Lembur di Kantor (Part 1)", "author": "Andi Wijaya", "likes": 135, "published_at": "2026-10-20", "text": "Pecah banget POV kantornya! Langsung aku share ke rekan kerja. Ditunggu lanjut episode 2 pas gajian haha ❤️"},
    {"ip_name": "IP Kedua (Maskot & Lifestyle)", "video_id": "dQw2IP20004", "video_title": "Cara Bikin Merch & Sticker IP yang Laku Keras (Tips Kreatif)", "author": "Tania Design", "likes": 58, "published_at": "2026-10-29", "text": "Bermanfaat banget buat kreator lokal! Penjelasannya jelas dan insightful."},
    {"ip_name": "IP Kedua (Maskot & Lifestyle)", "video_id": "dQw2IP20008", "video_title": "Unboxing Koleksi Edisi Terbatas Musim Gugur", "author": "Kevin R.", "likes": 24, "published_at": "2026-11-15", "text": "Videonya kepanjangan dan agak monoton, kurang jelas detail bahannya karena terlalu cepat kamera geser."},
    {"ip_name": "IP Kedua (Maskot & Lifestyle)", "video_id": "dQw2IP20009", "video_title": "Teaser Pengumuman Proyek Baru 2027", "author": "Lina P.", "likes": 19, "published_at": "2026-11-19", "text": "Kirain udah keluar trailernya, ternyata cuma teaser teks doang, agak kecewa sih tapi tetep nunggu rilisnya."},
    {"ip_name": "IP Kedua (Maskot & Lifestyle)", "video_id": "dQw2IP20003", "video_title": "Kenapa Anak Muda Suka Banget Sama Desain Karakter Retro?", "author": "Yoga Pratama", "likes": 67, "published_at": "2026-10-25", "text": "Analisisnya keren dan estetik banget editingnya! Coba bahas perbandingan karakter lokal vs Jepang di video berikutnya."},
]


def get_sample_competitor_data() -> dict[str, Any]:
    channels = [
        {
            "channel_id": "UC_SAMPLE_COMP_1",
            "channel_title": "Nusantara Lore Studio (Kompetitor A)",
            "custom_url": "@nusantaralore",
            "subscribers": 185000,
            "total_views": 18400000,
            "video_count": 142,
            "median_views": 42000,
            "avg_engagement_pct": 6.4,
            "top_outlier_video": "Kenapa Karakter Sampingan Ini Lebih Populer dari MC? (Bedah Lore)",
            "top_outlier_score": 5.8,
        },
        {
            "channel_id": "UC_SAMPLE_COMP_2",
            "channel_title": "Kopi & Karakter Daily (Kompetitor B)",
            "custom_url": "@kopikarakter",
            "subscribers": 94000,
            "total_views": 9600000,
            "video_count": 210,
            "median_views": 26500,
            "avg_engagement_pct": 7.9,
            "top_outlier_video": "POV: Hari Senin Karakter Maskot di Kereta Commuter (Part 3)",
            "top_outlier_score": 4.9,
        },
    ]

    raw_videos = [
        {
            "video_id": "cmpA0000001",
            "channel_title": "Nusantara Lore Studio (Kompetitor A)",
            "channel_subscribers": 185000,
            "title": "Kenapa Karakter Sampingan Ini Lebih Populer dari MC? (Bedah Lore)",
            "publish_date": "2026-10-20",
            "duration_sec": 490,
            "format_type": "Mid-Form (5–12m)",
            "views": 243600,
            "outlier_score": 5.8,
            "views_per_sub_ratio": 1.32,
            "likes": 15400,
            "comments": 1420,
            "engagement_rate_pct": 6.9,
            "youtube_url": "https://www.youtube.com",
        },
        {
            "video_id": "cmpB0000001",
            "channel_title": "Kopi & Karakter Daily (Kompetitor B)",
            "channel_subscribers": 94000,
            "title": "POV: Hari Senin Karakter Maskot di Kereta Commuter (Part 3)",
            "publish_date": "2026-10-28",
            "duration_sec": 54,
            "format_type": "Shorts (≤60s)",
            "views": 129850,
            "outlier_score": 4.9,
            "views_per_sub_ratio": 1.38,
            "likes": 11200,
            "comments": 840,
            "engagement_rate_pct": 9.27,
            "youtube_url": "https://www.youtube.com",
        },
        {
            "video_id": "cmpA0000002",
            "channel_title": "Nusantara Lore Studio (Kompetitor A)",
            "channel_subscribers": 185000,
            "title": "5 Rahasia Animasi 2D Hemat Budget Tapi Terlihat Bioskop!",
            "publish_date": "2026-11-02",
            "duration_sec": 58,
            "format_type": "Shorts (≤60s)",
            "views": 168000,
            "outlier_score": 4.0,
            "views_per_sub_ratio": 0.91,
            "likes": 12400,
            "comments": 690,
            "engagement_rate_pct": 7.79,
            "youtube_url": "https://www.youtube.com",
        },
        {
            "video_id": "cmpB0000002",
            "channel_title": "Kopi & Karakter Daily (Kompetitor B)",
            "channel_subscribers": 94000,
            "title": "3 Kesalahan Desain Maskot Brand yang Bikin Susah Viral",
            "publish_date": "2026-11-08",
            "duration_sec": 365,
            "format_type": "Mid-Form (5–12m)",
            "views": 84800,
            "outlier_score": 3.2,
            "views_per_sub_ratio": 0.9,
            "likes": 5940,
            "comments": 410,
            "engagement_rate_pct": 7.49,
            "youtube_url": "https://www.youtube.com",
        },
        {
            "video_id": "cmpA0000003",
            "channel_title": "Nusantara Lore Studio (Kompetitor A)",
            "channel_subscribers": 185000,
            "title": "Eps 4 Breakdown: Plot Twist Terbesar Season Ini!",
            "publish_date": "2026-11-12",
            "duration_sec": 420,
            "format_type": "Mid-Form (5–12m)",
            "views": 109200,
            "outlier_score": 2.6,
            "views_per_sub_ratio": 0.59,
            "likes": 6810,
            "comments": 720,
            "engagement_rate_pct": 6.9,
            "youtube_url": "https://www.youtube.com",
        },
        {
            "video_id": "cmpB0000003",
            "channel_title": "Kopi & Karakter Daily (Kompetitor B)",
            "channel_subscribers": 94000,
            "title": "Cara Kami Mengubah Komentar Fans Jadi Episode Baru (Behind The Scenes)",
            "publish_date": "2026-11-15",
            "duration_sec": 280,
            "format_type": "Short Video (1–5m)",
            "views": 63600,
            "outlier_score": 2.4,
            "views_per_sub_ratio": 0.68,
            "likes": 4520,
            "comments": 510,
            "engagement_rate_pct": 7.91,
            "youtube_url": "https://www.youtube.com",
        },
    ]

    for v in raw_videos:
        v["detected_hooks"] = _detect_hooks(v["title"])

    return summarize_competitor_videos(channels, raw_videos, [])
