"""Unit tests for Murup IP Social Insights Analyzer."""

from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from analyzer.diagnostics import analyze_portfolio, export_enriched_csv
from analyzer.retention import (
    analyze_retention_portfolio,
    export_retention_csv,
    parse_retention_from_upload,
    parse_retention_from_zip,
    scan_local_retention_folder,
)
from analyzer.sample_data import SAMPLE_COMMENTS, SAMPLE_IP1_CSV, SAMPLE_IP2_CSV, get_sample_competitor_data
from analyzer.sentiment import analyze_comments, export_sentiment_csv
from analyzer.youtube_csv import parse_youtube_studio_csv


class TestMurupAnalyzer(unittest.TestCase):
    def test_parse_english_youtube_studio_csv_skips_total(self) -> None:
        res = parse_youtube_studio_csv(SAMPLE_IP1_CSV, ip_name="IP 1")
        self.assertEqual(len(res["videos"]), 10)
        self.assertTrue(all(v["video_id"] != "Total" for v in res["videos"]))
        top = res["videos"][0]
        self.assertEqual(top["views"], 92400)
        self.assertAlmostEqual(top["ctr_pct"], 9.4)
        self.assertAlmostEqual(top["avg_view_pct"], 68.5)
        self.assertEqual(top["shares"], 2640)
        self.assertEqual(top["saves"], 1120)

    def test_parse_indonesian_youtube_studio_csv(self) -> None:
        id_csv = (
            "\ufeffKonten;Judul video;Waktu publikasi video;Durasi;Penayangan;Tayangan;"
            "Rasio klik-tayang tayangan (%);Persentase penayangan rata-rata (%);Dibagikan;Suka;Komentar ditambahkan\n"
            "Total;;;;15000;100000;7,2;60,5;200;800;50\n"
            "abc12345678;Kenapa Lore Ini Viral? Eps 1;12 Agu 2026;0:05:00;10000;60000;8,5;72,0;150;600;40\n"
            "xyz87654321;Update Event Bulanan;14 Agu 2026;0:03:00;5000;40000;4,1;38,0;50;200;10\n"
        )
        res = parse_youtube_studio_csv(id_csv, ip_name="IP Indo")
        self.assertEqual(len(res["videos"]), 2)
        v1 = res["videos"][0]
        self.assertEqual(v1["views"], 10000)
        self.assertAlmostEqual(v1["ctr_pct"], 8.5)
        self.assertAlmostEqual(v1["avg_view_pct"], 72.0)
        self.assertEqual(v1["duration_sec"], 300.0)
        self.assertEqual(v1["publish_date"], "2026-08-12")

    def test_portfolio_diagnostics_two_ips(self) -> None:
        ip1 = parse_youtube_studio_csv(SAMPLE_IP1_CSV, ip_name="IP Utama")
        ip2 = parse_youtube_studio_csv(SAMPLE_IP2_CSV, ip_name="IP Kedua")
        analysis = analyze_portfolio(ip1["videos"] + ip2["videos"])

        self.assertEqual(analysis["summary"]["total_ips"], 2)
        self.assertEqual(analysis["summary"]["total_videos"], 19)
        self.assertGreater(len(analysis["what_works"]), 0)
        self.assertGreater(len(analysis["what_doesnt"]), 0)
        self.assertEqual(len(analysis["ip_comparison"]), 2)

        # Verify all 4 quadrants exist in our realistic 2-IP dataset
        quads = set(analysis["quadrant_counts"].keys())
        self.assertIn("Scale Winner", quads)
        self.assertIn("Repackage Gem", quads)
        self.assertIn("Fix Retention", quads)
        self.assertIn("Rethink / Stop", quads)

        # Verify CSV export produces header + all 19 rows
        csv_out = export_enriched_csv(analysis["videos"])
        lines = [ln for ln in csv_out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 20)
        self.assertIn("diagnostic_quadrant", lines[0])

    def test_sentiment_analysis_bilingual(self) -> None:
        res = analyze_comments(SAMPLE_COMMENTS)
        self.assertEqual(res["total_comments"], len(SAMPLE_COMMENTS))
        self.assertGreater(res["counts"]["Positif"], 0)
        self.assertGreater(res["counts"]["Negatif"], 0)
        self.assertGreater(len(res["audience_requests"]), 0)
        self.assertGreater(len(res["pain_points"]), 0)

        csv_out = export_sentiment_csv(res["comments"])
        self.assertIn("is_request", csv_out)

    def test_sample_competitors(self) -> None:
        comp = get_sample_competitor_data()
        self.assertEqual(len(comp["channels"]), 2)
        self.assertGreater(len(comp["top_outliers"]), 0)
        self.assertGreater(len(comp["winning_hook_patterns"]), 0)

    def test_app_state_and_executive_brief(self) -> None:
        import app as murup_app

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_state = Path(tmpdir) / "test_state.json"
            st = murup_app.AppState(state_file=tmp_state, auto_discover_retention=False)
            st.load_sample_data()
            resp = st.build_response()
            self.assertTrue(resp["is_demo"])
            self.assertEqual(len(resp["ip_names"]), 2)
            self.assertEqual(resp["portfolio"]["summary"]["total_videos"], 19)

            md = murup_app.build_local_executive_markdown(st)
            self.assertIn("What Works", md)
            self.assertIn("What Doesn't Work", md)
            self.assertIn("Instagram Graph API", md)

    def test_real_retention_folder_scan_and_upload(self) -> None:
        ret_dir = Path("/Users/farisdzaki/Documents/Murup/data/RETENTION DATA")
        if not ret_dir.is_dir():
            return
        records = scan_local_retention_folder(ret_dir, ip_name="Hudocs")
        self.assertEqual(len(records), 11)
        analysis = analyze_retention_portfolio(records)
        self.assertEqual(analysis["total_videos"], 11)
        self.assertEqual(len(analysis["portfolio_avg_curve"]), 100)
        self.assertGreater(len(analysis["what_works"]), 0)
        self.assertGreater(len(analysis["what_doesnt"]), 0)

        # Also test browser-upload grouping path
        sample_folder = sorted(p for p in ret_dir.iterdir() if p.is_dir())[0]
        payload = [
            {
                "name": f.name,
                "relative_path": f"RETENTION DATA/{sample_folder.name}/{f.name}",
                "content": f.read_text(encoding="utf-8-sig", errors="ignore"),
            }
            for f in sample_folder.glob("*.csv")
        ]
        uploaded = parse_retention_from_upload(payload, ip_name="Hudocs")
        self.assertEqual(len(uploaded), 1)
        self.assertGreater(uploaded[0]["estimated_starts"], 0)

        csv_out = export_retention_csv(analysis["videos"])
        lines = [ln for ln in csv_out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 12)

    def test_manual_instagram_csv_cleaning_and_60d_cutoff(self) -> None:
        raw_ig = (
            ",,,,,,,,,\n"
            ",No,Subjek Konten,Tanggal Upload,Views,Likes,Comments,Repost,Share,Follows\n"
            ",1,MTB,31/07/26,10607,857,25,69,71,33\n"
            ",2,Pedagang Layangan,16/10/26,9555,49,2,7,3,0\n"
            ",3,Nyala di Balik Lensa 1,10/11/26,1227,75,6,12,1,3\n"
            ",4,Penjahit Keliling,11/12/26,426,23,0,5,0,0\n"
            ",5,,,,,,,,\n"
        )
        res = parse_youtube_studio_csv(
            raw_ig,
            ip_name="Nyala Lensa (Instagram)",
            platform="Instagram",
            cutoff_date="2026-12-19",
            window_days=60,
        )
        self.assertEqual(res["platform"], "Instagram")
        self.assertEqual(len(res["videos"]), 2)
        self.assertEqual(len(res["excluded_rows"]), 2)
        v1 = res["videos"][0]
        self.assertEqual(v1["title"], "Nyala di Balik Lensa 1")
        self.assertEqual(v1["publish_date"], "2026-11-10")
        self.assertEqual(v1["views"], 1227)
        self.assertEqual(v1["reposts"], 12)
        self.assertEqual(v1["shares"], 1)
        self.assertEqual(v1["subscribers"], 3)

        analysis = analyze_portfolio(res["videos"])
        self.assertEqual(analysis["ip_comparison"][0]["platform"], "Instagram")
        self.assertEqual(analysis["ip_comparison"][0]["total_reposts"], 17)

    def test_tiktok_daily_overview_csv(self) -> None:
        raw_tt = (
            '\ufeff"Date","Video Views","Profile Views","Likes","Comments","Shares"\n'
            '"October 21","306","4","12","0","0"\n'
            '"November 6","2122","15","177","2","6"\n'
            '"November 20","1058","22","49","4","39"\n'
        )
        res = parse_youtube_studio_csv(
            raw_tt,
            ip_name="Nyala Lensa (TikTok)",
            platform="TikTok",
            cutoff_date="2026-12-19",
            window_days=60,
        )
        self.assertEqual(len(res["videos"]), 3)
        self.assertEqual(res["videos"][0]["publish_date"], "2026-10-21")
        self.assertEqual(res["videos"][1]["day_of_week"], "Friday")
        self.assertEqual(res["videos"][2]["profile_views"], 22)
        self.assertEqual(res["videos"][2]["shares"], 39)
        self.assertEqual(res["videos"][0]["format_type"], "TikTok Daily Overview")

    def test_tiktok_content_csv_unescaped_quotes_and_60d_cutoff(self) -> None:
        raw_path = Path("/Users/farisdzaki/Documents/Murup/data/uploads/Nyala_Lensa_TikTok_content_raw.csv")
        if not raw_path.exists():
            return
        res = parse_youtube_studio_csv(
            raw_path.read_text(encoding="utf-8-sig"),
            ip_name="Nyala Lensa (TikTok)",
            platform="TikTok",
            cutoff_date="2026-12-21",
            window_days=60,
        )
        # 15 total rows -> 5 posted >60d ago excluded, 10 valid posts kept
        self.assertEqual(len(res["videos"]), 10)
        self.assertEqual(len(res["excluded_rows"]), 5)
        # Verify unescaped-quote rows (Suhada Oct 30 & Aminudin Nov 27) parsed exact views & dates
        by_date = {v["publish_date"]: v for v in res["videos"]}
        self.assertEqual(by_date["2026-10-30"]["views"], 1381)
        self.assertEqual(by_date["2026-11-27"]["views"], 523)
        self.assertEqual(by_date["2026-11-27"]["shares"], 6)
        self.assertEqual(by_date["2026-11-20"]["shares"], 41)
        self.assertIn("tiktok.com/@nyala_lensa/video/", by_date["2026-11-06"]["youtube_url"])

    def test_retention_zip_upload(self) -> None:
        ret_dir = Path("/Users/farisdzaki/Documents/Murup/data/RETENTION DATA")
        if not ret_dir.is_dir():
            return
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in ret_dir.rglob("*.csv"):
                zf.write(p, arcname=str(p.relative_to(ret_dir.parent)))
        zip_recs = parse_retention_from_zip(buf.getvalue(), ip_name="HuDocs")
        self.assertEqual(len(zip_recs), 11)
        self.assertTrue(all(r["avg_retention_pct"] > 0 for r in zip_recs))


if __name__ == "__main__":
    unittest.main()
