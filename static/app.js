/* Murup — Executive IP Insights Dashboard Client */

const state = {
  data: null,
  selectedIp: "ALL",
  activeTab: "overview",
  pendingCsvText: "",
  pendingFileName: "",
  pendingRetFiles: [],
  selectedRetIdx: 0,
};

const TAB_TITLES = {
  overview: "Executive Overview",
  matrix: "Content Matrix & CSV Export",
  retention: "Video Retention Lab (Kurva & Drop-Off)",
  sentiment: "Analisis Sentimen & Suara Audiens",
  competitors: "Radar Kanal Serupa (Kompetitor)",
  brief: "Executive Brief (Siap Presentasi)",
  instagram: "Instagram Graph API (Fase 2)",
};

function fmtNum(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString("id-ID");
}

function fmtCompact(n) {
  if (n === null || n === undefined) return "—";
  const num = Number(n);
  if (num >= 1_000_000) return (num / 1_000_000).toFixed(2).replace(/\.00$/, "") + "M";
  if (num >= 1_000) return (num / 1_000).toFixed(1).replace(/\.0$/, "") + "K";
  return String(num);
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function quadrantBadgeClass(q) {
  if (q === "Scale Winner") return "badge-scale";
  if (q === "Repackage Gem") return "badge-repackage";
  if (q === "Fix Retention") return "badge-fix";
  if (q === "Rethink / Stop") return "badge-stop";
  return "badge-neutral";
}

function quadrantColor(q) {
  if (q === "Scale Winner") return "#059669";
  if (q === "Repackage Gem") return "#d97706";
  if (q === "Fix Retention") return "#7c3aed";
  if (q === "Rethink / Stop") return "#dc2626";
  return "#2563eb";
}

function outlierClass(score) {
  if (score >= 2.0) return "outlier-high";
  if (score >= 1.0) return "outlier-mid";
  return "outlier-low";
}

async function fetchState() {
  const url = `/api/state?ip=${encodeURIComponent(state.selectedIp)}`;
  const res = await fetch(url);
  state.data = await res.json();
  renderAll();
}

function renderAll() {
  if (!state.data) return;
  const { is_demo, ip_names, dataset_meta, portfolio, sentiment, competitors, retention, last_ai_brief } = state.data;

  // Demo banner
  document.getElementById("demoBanner").classList.toggle("hidden", !is_demo);

  // Export CSV link respects IP filter
  document.getElementById("btnExportCsv").href = `/api/export/videos.csv?ip=${encodeURIComponent(state.selectedIp)}`;

  // Sidebar status
  const statusEl = document.getElementById("sidebarDatasetStatus");
  const verBadge = state.data.server_version
    ? `<span style="color:#60a5fa;font-weight:700">${esc(state.data.server_version)}</span>`
    : `<span style="color:#f87171;font-weight:700">Versi lama (perlu restart!)</span>`;
  if (!dataset_meta.length) {
    statusEl.innerHTML = `Server: ${verBadge}<br>Belum ada CSV diunggah.`;
  } else {
    statusEl.innerHTML =
      `Server: ${verBadge}<br><strong style="color:#fff">${is_demo ? "Dataset Demo Aktif" : "Dataset Aktual"}</strong><br>` +
      dataset_meta
        .map(
          (d) =>
            `• ${esc(d.ip_name)} <span style="color:#94a3b8">[${esc(d.platform || "YouTube")}]</span>: <strong>${d.video_count}</strong>`
        )
        .join("<br>");
  }

  // IP Switcher
  const switcher = document.getElementById("ipSwitcher");
  const chips = [
    `<button class="ip-chip ${state.selectedIp === "ALL" ? "active" : ""}" data-ip="ALL">Semua IP (${ip_names.length})</button>`,
    ...ip_names.map(
      (name) =>
        `<button class="ip-chip ${state.selectedIp === name ? "active" : ""}" data-ip="${esc(name)}">${esc(name)}</button>`
    ),
  ];
  switcher.innerHTML = chips.join("");
  switcher.querySelectorAll(".ip-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedIp = btn.dataset.ip;
      fetchState();
    });
  });

  renderOverview(portfolio);
  renderMatrix(portfolio);
  renderRetention(retention);
  renderSentiment(sentiment);
  renderCompetitors(competitors);
  if (last_ai_brief && last_ai_brief.report_markdown) {
    renderMarkdownBrief(last_ai_brief.report_markdown, last_ai_brief.provider, last_ai_brief.model);
  }
}

function renderOverview(portfolio) {
  const s = portfolio.summary || {};
  const kpiGrid = document.getElementById("kpiGrid");

  if (!s.total_videos) {
    kpiGrid.innerHTML = `<div class="kpi-card"><div class="kpi-label">Belum Ada Data</div><div class="kpi-value">0 Video</div><div class="kpi-sub">Unggah CSV YouTube Studio untuk melihat analisis.</div></div>`;
    document.getElementById("ipCompareGrid").innerHTML = "";
    document.getElementById("whatWorksList").innerHTML = `<p class="muted">Belum ada data.</p>`;
    document.getElementById("whatDoesntList").innerHTML = `<p class="muted">Belum ada data.</p>`;
    document.getElementById("scatterContainer").innerHTML = "";
    document.getElementById("actionPlanList").innerHTML = "";
    document.getElementById("hookPatternList").innerHTML = "";
    document.getElementById("durationList").innerHTML = "";
    return;
  }

  const kpis = [
    { label: "Total Views", val: fmtCompact(s.total_views), sub: `Median ${fmtNum(Math.round(s.median_views))} / konten` },
    s.total_impressions != null
      ? { label: "Total Impressions", val: fmtCompact(s.total_impressions), sub: s.avg_ctr_pct != null ? `Avg CTR ${s.avg_ctr_pct}%` : "Impressions" }
      : { label: "Avg Engagement Rate", val: s.avg_engagement_pct != null ? `${s.avg_engagement_pct}%` : "—", sub: "Likes + Comments + Repost + Share" },
    s.avg_retention_pct != null
      ? { label: "Avg Video Retention", val: `${s.avg_retention_pct}%`, sub: s.median_retention_pct != null ? `Median ${s.median_retention_pct}%` : "Avg % viewed" }
      : { label: "Total Reposts", val: s.total_reposts != null ? fmtCompact(s.total_reposts) : "—", sub: "Indikator distribusi ulang organik" },
    { label: "Total Shares", val: s.total_shares != null ? fmtCompact(s.total_shares) : "—", sub: s.avg_share_per_1k != null ? `${s.avg_share_per_1k} shares / 1K views` : "Indikator viralitas" },
    s.total_saves != null
      ? { label: "Saves / Playlist Adds", val: fmtCompact(s.total_saves), sub: `+${fmtCompact(s.total_subscribers)} subs/follows` }
      : { label: "New Follows / Subs", val: `+${fmtCompact(s.total_subscribers)}`, sub: "Konversi pengikut baru" },
    { label: "Breakout Winners", val: `${s.breakout_count} Konten`, sub: `≥2x median · ${s.underperformer_count} underperformer` },
  ];

  kpiGrid.innerHTML = kpis
    .map(
      (k) => `
      <div class="kpi-card">
        <div class="kpi-label">${k.label}</div>
        <div class="kpi-value">${k.val}</div>
        <div class="kpi-sub">${k.sub}</div>
      </div>`
    )
    .join("");

  // IP Comparison
  const ipGrid = document.getElementById("ipCompareGrid");
  ipGrid.innerHTML = (portfolio.ip_comparison || [])
    .map(
      (ip) => {
        const isSocial = (ip.platform || "").toLowerCase() !== "youtube";
        return `
      <div class="ip-card">
        <div class="ip-card-top">
          <h3>${esc(ip.ip_name)}</h3>
          <span class="badge badge-neutral">${esc(ip.platform || "YouTube")} · ${ip.video_count} Konten</span>
        </div>
        <div class="ip-metrics-mini">
          <div><div class="mini-stat-label">Total Views</div><div class="mini-stat-val">${fmtCompact(ip.total_views)}</div></div>
          <div><div class="mini-stat-label">Median Views</div><div class="mini-stat-val">${fmtCompact(ip.median_views)}</div></div>
          ${
            ip.avg_ctr_pct != null
              ? `<div><div class="mini-stat-label">Avg CTR</div><div class="mini-stat-val">${ip.avg_ctr_pct}%</div></div>`
              : `<div><div class="mini-stat-label">Avg Eng %</div><div class="mini-stat-val">${ip.avg_engagement_pct != null ? ip.avg_engagement_pct + "%" : "—"}</div></div>`
          }
          ${
            ip.avg_retention_pct != null
              ? `<div><div class="mini-stat-label">Avg Retensi</div><div class="mini-stat-val">${ip.avg_retention_pct}%</div></div>`
              : `<div><div class="mini-stat-label">Total Repost</div><div class="mini-stat-val">${ip.total_reposts != null ? fmtCompact(ip.total_reposts) : "—"}</div></div>`
          }
          <div><div class="mini-stat-label">Shares / 1K</div><div class="mini-stat-val">${ip.avg_share_per_1k != null ? ip.avg_share_per_1k : "—"}</div></div>
          <div><div class="mini-stat-label">${isSocial ? "Follows / 1K" : "Subs / 1K"}</div><div class="mini-stat-val">${ip.avg_sub_per_1k != null ? ip.avg_sub_per_1k : "—"}</div></div>
        </div>
        <div class="ip-top-winner">
          🏆 <strong>Top Outlier (${ip.top_video_outlier}x):</strong> ${esc(ip.top_video_title)} (${fmtCompact(ip.top_video_views)} views)
        </div>
      </div>`;
      }
    )
    .join("");

  // What Works & What Doesn't
  const renderInsights = (items) =>
    items.length
      ? items
          .map(
            (i) => `
        <div class="insight-item">
          <div class="insight-cat">${esc(i.category)}</div>
          <div class="insight-head">${esc(i.headline)}</div>
          <div class="insight-detail">${esc(i.detail)}</div>
        </div>`
          )
          .join("")
      : `<p class="muted">Belum cukup sinyal untuk kategori ini.</p>`;

  document.getElementById("whatWorksList").innerHTML = renderInsights(portfolio.what_works || []);
  document.getElementById("whatDoesntList").innerHTML = renderInsights(portfolio.what_doesnt || []);

  // Action Plan
  document.getElementById("actionPlanList").innerHTML = (portfolio.action_plan || [])
    .map(
      (a) => `
      <div class="action-card">
        <div class="action-priority">${esc(a.priority)}</div>
        <div class="action-title">${esc(a.title)}</div>
        <div class="muted">${esc(a.impact)}</div>
        ${
          a.targets && a.targets.length
            ? `<ul class="action-targets">${a.targets.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`
            : ""
        }
      </div>`
    )
    .join("");

  // Scatter plot CTR vs Retention
  renderScatterChart(portfolio.videos || [], s.median_ctr_pct, s.median_retention_pct);

  // Hook Patterns
  const hooks = portfolio.hook_analysis || [];
  const maxHookOut = Math.max(...hooks.map((h) => h.avg_outlier), 1);
  document.getElementById("hookPatternList").innerHTML = hooks.length
    ? hooks
        .map((h) => {
          const pct = Math.min((h.avg_outlier / maxHookOut) * 100, 100);
          const lift = h.lift_vs_rest_pct;
          const liftSign = lift >= 0 ? `+${lift}%` : `${lift}%`;
          const barClass = lift >= 10 ? "bar-fill-green" : lift <= -10 ? "bar-fill-red" : "";
          return `
            <div class="bar-row">
              <div class="bar-top">
                <span><strong>${esc(h.label)}</strong> <span class="muted">(${h.count} video)</span></span>
                <span><strong>${h.avg_outlier}x</strong> <span class="muted">(${liftSign})</span></span>
              </div>
              <div class="bar-track"><div class="bar-fill ${barClass}" style="width:${pct}%"></div></div>
            </div>`;
        })
        .join("")
    : `<p class="muted">Belum ada pola judul yang terdeteksi.</p>`;

  // Duration Sweet Spot
  const durs = portfolio.duration_analysis || [];
  const maxDurOut = Math.max(...durs.map((d) => d.avg_outlier), 1);
  document.getElementById("durationList").innerHTML = durs.length
    ? durs
        .map((d) => {
          const pct = Math.min((d.avg_outlier / maxDurOut) * 100, 100);
          const retStr = d.avg_retention_pct != null ? ` · Retensi ${d.avg_retention_pct}%` : "";
          return `
            <div class="bar-row">
              <div class="bar-top">
                <span><strong>${esc(d.format)}</strong> <span class="muted">(${d.count} video${retStr})</span></span>
                <span><strong>${d.avg_outlier}x</strong> <span class="muted">(${fmtCompact(d.avg_views)} avg)</span></span>
              </div>
              <div class="bar-track"><div class="bar-fill bar-fill-green" style="width:${pct}%"></div></div>
            </div>`;
        })
        .join("")
    : `<p class="muted">Kolom durasi belum tersedia di CSV.</p>`;
}

function renderScatterChart(videos, medianCtr, medianRet) {
  const container = document.getElementById("scatterContainer");
  const pts = videos.filter((v) => v.ctr_pct != null && v.avg_view_pct != null);
  if (!pts.length) {
    // Fallback for Instagram & TikTok (no CTR): render chronological timeline bar chart (oldest -> newest)
    const dated = [...videos]
      .filter((v) => v.publish_date)
      .sort((a, b) => (a.publish_date || "").localeCompare(b.publish_date || ""));
    if (!dated.length) {
      container.innerHTML = `<p class="muted" style="padding:20px 0;">Belum cukup data tanggal atau CTR/Retensi untuk grafik.</p>`;
      return;
    }
    const W = 680;
    const H = 310;
    const pad = { top: 24, right: 20, bottom: 56, left: 56 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const maxV = Math.max(...dated.map((d) => d.views || 0), 10) * 1.12;
    const slotW = plotW / dated.length;
    const barW = Math.max(12, Math.min(38, slotW * 0.62));
    const sy = (val) => pad.top + plotH - (val / maxV) * plotH;

    const bars = dated
      .map((d, i) => {
        const cx = pad.left + i * slotW + slotW / 2;
        const x = cx - barW / 2;
        const y = sy(d.views || 0);
        const h = Math.max(2, pad.top + plotH - y);
        const col = d.outlier_score >= 1.5 ? "#059669" : d.outlier_score >= 1.0 ? "#2563eb" : "#94a3b8";
        const shortDt = (d.publish_date || "").slice(5);
        return `
          <rect class="tl-bar" data-idx="${i}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${col}" fill-opacity="0.88" style="cursor:pointer" />
          <text x="${cx.toFixed(1)}" y="${(y - 5).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#334155">${fmtCompact(d.views)}</text>
          <text x="${cx.toFixed(1)}" y="${pad.top + plotH + 16}" text-anchor="middle" font-size="9.5" fill="#475569">${esc(shortDt)}</text>
        `;
      })
      .join("");

    container.innerHTML = `
      <div class="muted" style="font-size:12px;margin-bottom:6px">📅 <strong>Grafik Kronologis Views</strong> (Terlama → Terbaru · arahkan kursor ke batang untuk detail retensi &amp; interaksi)</div>
      <svg viewBox="0 0 ${W} ${H}" width="100%" style="max-height:320px;display:block">
        <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${pad.left + plotW}" y2="${pad.top + plotH}" stroke="#cbd5e1" stroke-width="1.5" />
        <line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${pad.top + plotH}" stroke="#cbd5e1" stroke-width="1.5" />
        <text x="${pad.left - 8}" y="${pad.top + 6}" text-anchor="end" font-size="10" fill="#64748b">${fmtCompact(Math.round(maxV))}</text>
        <text x="${pad.left - 8}" y="${pad.top + plotH}" text-anchor="end" font-size="10" fill="#64748b">0</text>
        ${bars}
        <text x="${pad.left + plotW / 2}" y="${H - 8}" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">Tanggal Publikasi (MM-DD · Urutan Kronologis)</text>
      </svg>
    `;

    const tooltip = document.getElementById("chartTooltip");
    container.querySelectorAll(".tl-bar").forEach((el) => {
      const p = dated[Number(el.dataset.idx)];
      el.addEventListener("mouseenter", (e) => {
        tooltip.innerHTML = `
          <div style="font-weight:700;margin-bottom:4px">${esc(p.title)}</div>
          <div style="color:#94a3b8;margin-bottom:6px">${esc(p.publish_date)} · ${esc(p.ip_name)}</div>
          <div>Views: <strong>${fmtNum(p.views)}</strong> (${p.outlier_score}x median)</div>
          ${p.avg_view_pct != null ? `<div>Watched Full Video: <strong>${p.avg_view_pct}%</strong>${p.avg_view_duration_sec != null ? ` (Avg ${p.avg_view_duration_sec}s)` : ""}</div>` : ""}
          <div>Likes: <strong>${fmtNum(p.likes)}</strong> · Shares: <strong>${fmtNum(p.shares)}</strong> · Saves: <strong>${p.saves != null ? fmtNum(p.saves) : "—"}</strong></div>
        `;
        tooltip.classList.remove("hidden");
        positionTooltip(e);
      });
      el.addEventListener("mousemove", positionTooltip);
      el.addEventListener("mouseleave", () => tooltip.classList.add("hidden"));
    });
    return;
  }

  const W = 680;
  const H = 320;
  const pad = { top: 24, right: 26, bottom: 42, left: 52 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const maxX = Math.max(...pts.map((p) => p.ctr_pct), medianCtr || 0, 10) * 1.1;
  const minX = 0;
  const maxY = Math.max(...pts.map((p) => p.avg_view_pct), medianRet || 0, 80) * 1.08;
  const minY = 0;

  const sx = (val) => pad.left + ((val - minX) / (maxX - minX)) * plotW;
  const sy = (val) => pad.top + plotH - ((val - minY) / (maxY - minY)) * plotH;

  const mx = sx(medianCtr || maxX / 2);
  const my = sy(medianRet || maxY / 2);

  const circles = pts
    .map((p, idx) => {
      const cx = sx(p.ctr_pct).toFixed(1);
      const cy = sy(p.avg_view_pct).toFixed(1);
      const r = Math.max(6, Math.min(18, 5 + Math.sqrt(p.outlier_score) * 5.2)).toFixed(1);
      const col = quadrantColor(p.diagnostic_quadrant);
      return `<circle class="scatter-pt" data-idx="${idx}" cx="${cx}" cy="${cy}" r="${r}" fill="${col}" fill-opacity="0.82" stroke="#ffffff" stroke-width="2" style="cursor:pointer" />`;
    })
    .join("");

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" style="max-height:330px;display:block">
      <!-- Subtle quadrant backgrounds -->
      <rect x="${mx}" y="${pad.top}" width="${pad.left + plotW - mx}" height="${my - pad.top}" fill="#ecfdf5" opacity="0.55" />
      <rect x="${pad.left}" y="${pad.top}" width="${mx - pad.left}" height="${my - pad.top}" fill="#fffbeb" opacity="0.55" />
      <rect x="${mx}" y="${my}" width="${pad.left + plotW - mx}" height="${pad.top + plotH - my}" fill="#f5f3ff" opacity="0.55" />
      <rect x="${pad.left}" y="${my}" width="${mx - pad.left}" height="${pad.top + plotH - my}" fill="#fef2f2" opacity="0.55" />

      <!-- Axes -->
      <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${pad.left + plotW}" y2="${pad.top + plotH}" stroke="#cbd5e1" stroke-width="1.5" />
      <line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${pad.top + plotH}" stroke="#cbd5e1" stroke-width="1.5" />

      <!-- Median dashed lines -->
      <line x1="${mx}" y1="${pad.top}" x2="${mx}" y2="${pad.top + plotH}" stroke="#64748b" stroke-dasharray="4 4" stroke-width="1.2" />
      <line x1="${pad.left}" y1="${my}" x2="${pad.left + plotW}" y2="${my}" stroke="#64748b" stroke-dasharray="4 4" stroke-width="1.2" />

      <!-- Quadrant corner labels -->
      <text x="${pad.left + plotW - 6}" y="${pad.top + 16}" text-anchor="end" fill="#059669" font-size="11" font-weight="700">SCALE WINNERS</text>
      <text x="${pad.left + 8}" y="${pad.top + 16}" text-anchor="start" fill="#b45309" font-size="11" font-weight="700">REPACKAGE GEMS</text>
      <text x="${pad.left + plotW - 6}" y="${pad.top + plotH - 8}" text-anchor="end" fill="#6d28d9" font-size="11" font-weight="700">FIX RETENTION</text>
      <text x="${pad.left + 8}" y="${pad.top + plotH - 8}" text-anchor="start" fill="#b91c1c" font-size="11" font-weight="700">RETHINK / STOP</text>

      <!-- Axis labels -->
      <text x="${pad.left + plotW / 2}" y="${H - 8}" text-anchor="middle" fill="#475569" font-size="11.5" font-weight="600">Impressions CTR (%) — Daya Tarik Packaging / Thumbnail (Median ${medianCtr}%)</text>
      <text x="15" y="${pad.top + plotH / 2}" text-anchor="middle" fill="#475569" font-size="11.5" font-weight="600" transform="rotate(-90 15 ${pad.top + plotH / 2})">Video Retention (%) (Median ${medianRet}%)</text>

      ${circles}
    </svg>
  `;

  const tooltip = document.getElementById("chartTooltip");
  container.querySelectorAll(".scatter-pt").forEach((el) => {
    const p = pts[Number(el.dataset.idx)];
    el.addEventListener("mouseenter", (e) => {
      tooltip.innerHTML = `
        <div style="font-weight:700;margin-bottom:4px">${esc(p.title)}</div>
        <div style="color:#94a3b8;margin-bottom:6px">${esc(p.ip_name)} · ${esc(p.diagnostic_quadrant)}</div>
        <div>Views: <strong>${fmtNum(p.views)}</strong> (${p.outlier_score}x median)</div>
        <div>CTR: <strong>${p.ctr_pct}%</strong> · Retensi: <strong>${p.avg_view_pct}%</strong></div>
        <div style="margin-top:6px;color:#cbd5e1;font-size:11.5px">💡 ${esc(p.recommended_action)}</div>
      `;
      tooltip.classList.remove("hidden");
      positionTooltip(e);
    });
    el.addEventListener("mousemove", positionTooltip);
    el.addEventListener("mouseleave", () => tooltip.classList.add("hidden"));
  });
}

function positionTooltip(e) {
  const tooltip = document.getElementById("chartTooltip");
  const x = Math.min(e.clientX + 14, window.innerWidth - 310);
  const y = Math.min(e.clientY + 14, window.innerHeight - 160);
  tooltip.style.left = `${x}px`;
  tooltip.style.top = `${y}px`;
}

function renderMatrix(portfolio) {
  const tbody = document.getElementById("videosTableBody");
  const query = (document.getElementById("matrixSearch").value || "").toLowerCase();
  const quad = document.getElementById("matrixQuadrantFilter").value;
  const sortBy = document.getElementById("matrixSortBy")?.value || "date_asc";

  const filtered = (portfolio.videos || []).filter((v) => {
    if (quad !== "ALL" && v.diagnostic_quadrant !== quad) return false;
    if (query && !(v.title || "").toLowerCase().includes(query) && !(v.ip_name || "").toLowerCase().includes(query)) {
      return false;
    }
    return true;
  });

  filtered.sort((a, b) => {
    if (sortBy === "date_asc") return (a.publish_date || "9999-99-99").localeCompare(b.publish_date || "9999-99-99");
    if (sortBy === "date_desc") return (b.publish_date || "").localeCompare(a.publish_date || "");
    if (sortBy === "views_desc") return (b.views || 0) - (a.views || 0);
    if (sortBy === "retention_desc") return (b.avg_view_pct ?? -1) - (a.avg_view_pct ?? -1);
    if (sortBy === "shares_desc") return (b.shares ?? -1) - (a.shares ?? -1);
    return (b.outlier_score || 0) - (a.outlier_score || 0) || (b.views || 0) - (a.views || 0);
  });

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="11" class="muted" style="text-align:center;padding:24px;">Tidak ada konten yang cocok dengan filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map(
      (v) => `
      <tr>
        <td style="white-space:nowrap;font-size:12.5px;color:#475569">${esc(v.publish_date || "—")}</td>
        <td>
          <div class="video-title-cell">${esc(v.title)}</div>
          <div class="video-meta-sub">${esc(v.ip_name)} · ${esc(v.format_type)}</div>
        </td>
        <td><span class="outlier-pill ${outlierClass(v.outlier_score)}">${v.outlier_score}x</span></td>
        <td><span class="badge ${quadrantBadgeClass(v.diagnostic_quadrant)}">${esc(v.diagnostic_quadrant)}</span></td>
        <td class="num"><strong>${fmtNum(v.views)}</strong></td>
        <td class="num">${v.impressions != null ? fmtCompact(v.impressions) : "—"}</td>
        <td class="num">${v.ctr_pct != null ? v.ctr_pct + "%" : "—"}</td>
        <td class="num">${v.avg_view_pct != null ? v.avg_view_pct + "%" : "—"}</td>
        <td class="num">${v.shares != null ? `${fmtNum(v.shares)} <span class="muted">(${v.share_per_1k})</span>` : "—"}</td>
        <td class="num">${v.saves != null ? fmtNum(v.saves) : "—"}</td>
        <td style="max-width:240px;font-size:12px;color:#334155">${esc(v.recommended_action)}</td>
      </tr>`
    )
    .join("");
}

function retDiagBadgeClass(diag) {
  if (diag === "Hook & Story Winner") return "badge-scale";
  if (diag === "Strong Story, Leaky Intro") return "badge-repackage";
  if (diag === "Strong Hook, Mid-Video Sag") return "badge-fix";
  return "badge-stop";
}

function renderRetention(ret) {
  const pill = document.getElementById("retentionCountPill");
  const kpiGrid = document.getElementById("retKpiGrid");
  const videoSelect = document.getElementById("retVideoSelect");
  const worksEl = document.getElementById("retWorksList");
  const doesntEl = document.getElementById("retDoesntList");
  const zonesEl = document.getElementById("retDropZonesList");
  const tbody = document.getElementById("retTableBody");

  const videos = (ret && ret.videos) || [];
  pill.textContent = String(videos.length);

  if (!videos.length) {
    kpiGrid.innerHTML = `<div class="kpi-card"><div class="kpi-label">Belum Ada Folder Retensi</div><div class="kpi-value">0 Video</div><div class="kpi-sub">Upload folder atau klik "Scan data/RETENTION DATA".</div></div>`;
    videoSelect.innerHTML = "";
    document.getElementById("retSelectedMeta").innerHTML = `<span class="muted">Pilih folder retensi terlebih dahulu untuk melihat kurva.</span>`;
    document.getElementById("retCurveContainer").innerHTML = "";
    worksEl.innerHTML = `<p class="muted">Belum ada data.</p>`;
    doesntEl.innerHTML = `<p class="muted">Belum ada data.</p>`;
    zonesEl.innerHTML = "";
    tbody.innerHTML = `<tr><td colspan="10" class="muted" style="text-align:center;padding:24px">Belum ada data retensi yang dimuat.</td></tr>`;
    return;
  }

  if (state.selectedRetIdx >= videos.length) state.selectedRetIdx = 0;

  const s = ret.summary || {};
  const vsYtStr = s.avg_vs_youtube_pct != null ? `${s.avg_vs_youtube_pct >= 0 ? "+" : ""}${s.avg_vs_youtube_pct}%` : "—";
  const kpis = [
    { label: "Video Retensi Dianalisis", val: `${s.total_videos} Video`, sub: `Est. ${fmtCompact(s.total_estimated_starts)} total starts` },
    { label: "Rata-rata Retensi", val: `${s.avg_retention_pct}%`, sub: `Median ${s.median_retention_pct}%` },
    { label: "Hook Hold @ 10%", val: s.avg_hook_10_pct != null ? `${s.avg_hook_10_pct}%` : "—", sub: `Avg intro drop -${s.avg_hook_drop_0_10} poin` },
    { label: "Mid-Story Hold @ 50%", val: s.avg_mid_50_pct != null ? `${s.avg_mid_50_pct}%` : "—", sub: "Daya tahan alur cerita" },
    { label: "Completion @ 95%", val: s.avg_end_95_pct != null ? `${s.avg_end_95_pct}%` : "—", sub: "Penonton sampai akhir" },
    { label: "vs Benchmark YouTube", val: vsYtStr, sub: `${s.intro_cliff_count} video drop terbesar di 0–10%` },
  ];

  kpiGrid.innerHTML = kpis
    .map(
      (k) => `
      <div class="kpi-card">
        <div class="kpi-label">${k.label}</div>
        <div class="kpi-value">${k.val}</div>
        <div class="kpi-sub">${k.sub}</div>
      </div>`
    )
    .join("");

  videoSelect.innerHTML = videos
    .map((v, idx) => `<option value="${idx}" ${idx === state.selectedRetIdx ? "selected" : ""}>[${v.avg_retention_pct}%] ${esc(v.title)}</option>`)
    .join("");

  // Insights
  const renderInsights = (items) =>
    items.length
      ? items
          .map(
            (i) => `
        <div class="insight-item">
          <div class="insight-cat">${esc(i.category)}</div>
          <div class="insight-head">${esc(i.headline)}</div>
          <div class="insight-detail">${esc(i.detail)}</div>
        </div>`
          )
          .join("")
      : `<p class="muted">Belum cukup sinyal.</p>`;

  worksEl.innerHTML = renderInsights(ret.what_works || []);
  doesntEl.innerHTML = renderInsights(ret.what_doesnt || []);

  // Drop Zones
  const zones = ret.common_drop_zones || [];
  const maxLoss = Math.max(...zones.map((z) => Math.abs(z.avg_points_lost)), 1);
  zonesEl.innerHTML = zones
    .map((z) => {
      const w = Math.min((Math.abs(z.avg_points_lost) / maxLoss) * 100, 100);
      const isHeavy = z.avg_points_lost >= 15 || z.cliff_video_count >= 3;
      return `
        <div class="bar-row">
          <div class="bar-top">
            <span><strong>${esc(z.zone)}</strong> <span class="muted">(${z.cliff_video_count} video mengalami drop tertajam di sini)</span></span>
            <span><strong>-${z.avg_points_lost} poin</strong> <span class="muted">rata-rata hilang</span></span>
          </div>
          <div class="bar-track"><div class="bar-fill ${isHeavy ? "bar-fill-red" : ""}" style="width:${w}%"></div></div>
        </div>`;
    })
    .join("");

  // Table
  tbody.innerHTML = videos
    .map((v, idx) => {
      const vsYt = v.avg_vs_youtube_pct != null ? `${v.avg_vs_youtube_pct >= 0 ? "+" : ""}${v.avg_vs_youtube_pct}%` : "—";
      const subCmp =
        v.subscribed_avg_ret != null && v.non_subscribed_avg_ret != null
          ? `${v.subscribed_avg_ret}% / ${v.non_subscribed_avg_ret}%`
          : "—";
      return `
        <tr class="ret-row-clickable ${idx === state.selectedRetIdx ? "ret-row-active" : ""}" data-ret-idx="${idx}">
          <td>
            <div class="video-title-cell">${esc(v.title)}</div>
            <div class="video-meta-sub">${esc(v.ip_name)} · ${esc(v.retention_recommendation)}</div>
          </td>
          <td><span class="badge ${retDiagBadgeClass(v.retention_diagnosis)}">${esc(v.retention_diagnosis)}</span></td>
          <td class="num">${fmtCompact(v.estimated_starts)}</td>
          <td class="num"><strong>${v.avg_retention_pct}%</strong></td>
          <td class="num">${v.ret_at_10 != null ? v.ret_at_10 + "%" : "—"}</td>
          <td class="num">${v.ret_at_50 != null ? v.ret_at_50 + "%" : "—"}</td>
          <td class="num">${v.ret_at_95 != null ? v.ret_at_95 + "%" : "—"}</td>
          <td class="num" style="color:${(v.avg_vs_youtube_pct || 0) >= 0 ? "#059669" : "#dc2626"};font-weight:700">${vsYt}</td>
          <td class="num">Pos <strong>${v.biggest_drop_pos ?? "—"}%</strong> <span class="muted">(-${v.biggest_drop_delta})</span></td>
          <td class="num">${subCmp}</td>
        </tr>`;
    })
    .join("");

  tbody.querySelectorAll(".ret-row-clickable").forEach((tr) => {
    tr.addEventListener("click", () => {
      state.selectedRetIdx = Number(tr.dataset.retIdx);
      renderRetention(state.data.retention);
      document.getElementById("retCurveContainer").scrollIntoView({ behavior: "smooth", block: "center" });
    });
  });

  renderRetentionCurve(ret);
}

function renderRetentionCurve(ret) {
  const videos = (ret && ret.videos) || [];
  const container = document.getElementById("retCurveContainer");
  const metaEl = document.getElementById("retSelectedMeta");
  if (!videos.length) return;

  const v = videos[state.selectedRetIdx] || videos[0];
  const mode = document.getElementById("retModeSelect").value;

  const vsYtText = v.avg_vs_youtube_pct != null ? `${v.avg_vs_youtube_pct >= 0 ? "+" : ""}${v.avg_vs_youtube_pct}% vs YouTube` : "";
  metaEl.innerHTML = `
    <span class="badge ${retDiagBadgeClass(v.retention_diagnosis)}">${esc(v.retention_diagnosis)}</span>
    <span><strong>${esc(v.title)}</strong></span>
    <span class="muted">Est. Starts: <strong>${fmtNum(v.estimated_starts)}</strong></span>
    <span class="muted">Avg Retensi: <strong>${v.avg_retention_pct}%</strong> ${vsYtText ? `(${vsYtText})` : ""}</span>
    <span class="muted">Drop Terbesar: <strong>Posisi ${v.biggest_drop_pos}% (-${v.biggest_drop_delta} poin)</strong>${v.peak_stop_count ? ` · Puncak keluar: ${fmtNum(v.peak_stop_count)} di ${v.peak_stop_pos}%` : ""}</span>
    ${v.top_spike_pos ? `<span class="muted">Momen Re-watch: <strong>Posisi ${v.top_spike_pos}% (+${v.top_spike_gain} poin)</strong></span>` : ""}
  `;

  // Choose series based on mode
  let series = [];
  let showStoppedBars = false;
  if (mode === "subscribers") {
    series = [
      { label: "Subscribed", color: "#2563eb", dash: "", data: v.curves.subscribed || [] },
      { label: "Not Subscribed", color: "#059669", dash: "", data: v.curves.non_subscribed || [] },
      { label: "All Viewers", color: "#94a3b8", dash: "4 4", data: v.curves.all || [] },
    ];
  } else if (mode === "new_returning") {
    series = [
      { label: "New Viewers", color: "#059669", dash: "", data: v.curves.new_viewers || [] },
      { label: "Returning Viewers", color: "#7c3aed", dash: "", data: v.curves.returning_viewers || [] },
      { label: "All Viewers", color: "#94a3b8", dash: "4 4", data: v.curves.all || [] },
    ];
  } else if (mode === "dropoff") {
    showStoppedBars = true;
    series = [
      { label: "Video Ini (All)", color: "#2563eb", dash: "", data: v.curves.all || [] },
      { label: "Rata-rata Portfolio", color: "#64748b", dash: "4 4", data: ret.portfolio_avg_curve || [] },
    ];
  } else {
    series = [
      { label: "Video Ini", color: "#2563eb", dash: "", data: v.curves.all || [] },
      { label: "Rata-rata Portfolio", color: "#64748b", dash: "5 4", data: ret.portfolio_avg_curve || [] },
      { label: "Top Winners Avg", color: "#059669", dash: "2 3", data: ret.top_winners_curve || [] },
    ];
  }

  const W = 920;
  const H = 310;
  const pad = { top: 24, right: 24, bottom: 38, left: 48 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const allVals = series.flatMap((s) => s.data.filter((x) => x != null));
  const maxY = Math.max(100, ...allVals);
  const sx = (pos) => pad.left + (pos / 99) * plotW;
  const sy = (val) => pad.top + plotH - (val / maxY) * plotH;

  // Gridlines
  const yTicks = [0, 25, 50, 75, 100];
  const gridLines = yTicks
    .map((t) => {
      const y = sy(t).toFixed(1);
      return `<line x1="${pad.left}" y1="${y}" x2="${pad.left + plotW}" y2="${y}" stroke="#e2e8f0" stroke-width="1" />
              <text x="${pad.left - 8}" y="${Number(y) + 4}" text-anchor="end" font-size="11" fill="#64748b">${t}%</text>`;
    })
    .join("");

  const xTicks = [0, 10, 25, 50, 75, 95];
  const xLabels = xTicks
    .map((t) => {
      const x = sx(t).toFixed(1);
      return `<line x1="${x}" y1="${pad.top}" x2="${x}" y2="${pad.top + plotH}" stroke="#f1f5f9" stroke-width="1" />
              <text x="${x}" y="${pad.top + plotH + 18}" text-anchor="middle" font-size="11" fill="#64748b">${t}%</text>`;
    })
    .join("");

  // Optional stopped-watching bars
  let barsSvg = "";
  const stopped = v.curves.stopped || [];
  if (showStoppedBars && stopped.length) {
    const maxStop = Math.max(...stopped.slice(1, 95), 1);
    barsSvg = stopped
      .map((cnt, pos) => {
        if (pos < 1 || pos > 96) return "";
        const bh = (cnt / maxStop) * (plotH * 0.55);
        const x = (sx(pos) - plotW / 200).toFixed(1);
        const y = (pad.top + plotH - bh).toFixed(1);
        return `<rect x="${x}" y="${y}" width="${Math.max(3, plotW / 110).toFixed(1)}" height="${bh.toFixed(1)}" fill="#ef4444" opacity="0.35" />`;
      })
      .join("");
  }

  // Line paths
  const pathsSvg = series
    .map((s) => {
      const pts = [];
      for (let i = 0; i < s.data.length; i++) {
        if (s.data[i] != null) pts.push(`${sx(i).toFixed(1)},${sy(s.data[i]).toFixed(1)}`);
      }
      if (!pts.length) return "";
      return `<polyline fill="none" stroke="${s.color}" stroke-width="${s.dash ? 2 : 2.8}" stroke-dasharray="${s.dash}" points="${pts.join(" ")}" />`;
    })
    .join("");

  // Steepest drop marker
  let dropMarker = "";
  if (v.biggest_drop_pos != null && v.curves.all[v.biggest_drop_pos] != null) {
    const dx = sx(v.biggest_drop_pos).toFixed(1);
    const dy = sy(v.curves.all[v.biggest_drop_pos]).toFixed(1);
    dropMarker = `<circle cx="${dx}" cy="${dy}" r="6" fill="#dc2626" stroke="#fff" stroke-width="2" />`;
  }

  // Hover hit columns (100 vertical strips)
  const hitStrips = Array.from({ length: 100 }, (_, pos) => {
    const w = plotW / 100;
    const x = pad.left + pos * w;
    return `<rect class="ret-hit" data-pos="${pos}" x="${x.toFixed(1)}" y="${pad.top}" width="${(w + 0.5).toFixed(1)}" height="${plotH}" fill="transparent" style="cursor:crosshair" />`;
  }).join("");

  const legendHtml = series
    .map(
      (s) => `<span class="leg-item"><i class="dot" style="background:${s.color}"></i>${esc(s.label)}</span>`
    )
    .join("") + (showStoppedBars ? `<span class="leg-item"><i class="dot" style="background:#ef4444;opacity:0.55"></i>Jumlah Berhenti Menonton</span>` : "");

  container.innerHTML = `
    <div class="legend" style="margin-bottom:8px">${legendHtml} <span class="leg-item"><i class="dot dot-stop"></i>Titik Drop Tertajam (${v.biggest_drop_pos ?? "—"}%)</span></div>
    <svg viewBox="0 0 ${W} ${H}" width="100%" style="max-height:320px;display:block">
      <!-- Intro 0-10% shaded zone -->
      <rect x="${sx(0)}" y="${pad.top}" width="${(sx(10) - sx(0)).toFixed(1)}" height="${plotH}" fill="#fef3c7" opacity="0.4" />
      <text x="${((sx(0) + sx(10)) / 2).toFixed(1)}" y="${pad.top + 13}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#b45309">HOOK 0-10%</text>
      ${gridLines}
      ${xLabels}
      ${barsSvg}
      ${pathsSvg}
      ${dropMarker}
      <line id="retHoverLine" x1="0" y1="${pad.top}" x2="0" y2="${pad.top + plotH}" stroke="#0f172a" stroke-dasharray="3 3" stroke-width="1" opacity="0" />
      <text x="${pad.left + plotW / 2}" y="${H - 4}" text-anchor="middle" font-size="11" fill="#475569" font-weight="600">Posisi Durasi Video (%)</text>
      ${hitStrips}
    </svg>
  `;

  const tooltip = document.getElementById("chartTooltip");
  const hoverLine = document.getElementById("retHoverLine");
  container.querySelectorAll(".ret-hit").forEach((el) => {
    const pos = Number(el.dataset.pos);
    el.addEventListener("mouseenter", (e) => {
      hoverLine.setAttribute("x1", sx(pos).toFixed(1));
      hoverLine.setAttribute("x2", sx(pos).toFixed(1));
      hoverLine.setAttribute("opacity", "0.6");

      const vsYtVal = v.curves.vs_youtube?.[pos];
      const stopVal = v.curves.stopped?.[pos];
      const startVal = v.curves.started?.[pos];
      const lines = series
        .map((s) => `<div><span style="color:${s.color}">●</span> ${esc(s.label)}: <strong>${s.data[pos] != null ? s.data[pos] + "%" : "—"}</strong></div>`)
        .join("");

      tooltip.innerHTML = `
        <div style="font-weight:700;margin-bottom:4px">Posisi Video: ${pos}%</div>
        ${lines}
        ${vsYtVal != null ? `<div style="margin-top:4px;color:#cbd5e1">vs YouTube: <strong>${vsYtVal >= 0 ? "+" : ""}${vsYtVal}%</strong></div>` : ""}
        ${stopVal != null ? `<div style="color:#fca5a5">Berhenti di titik ini: <strong>${fmtNum(stopVal)}</strong> (Mulai: ${fmtNum(startVal)})</div>` : ""}
      `;
      tooltip.classList.remove("hidden");
      positionTooltip(e);
    });
    el.addEventListener("mousemove", positionTooltip);
    el.addEventListener("mouseleave", () => {
      hoverLine.setAttribute("opacity", "0");
      tooltip.classList.add("hidden");
    });
  });
}

function renderSentiment(sent) {
  const badge = document.getElementById("netSentimentBadge");
  const barWrap = document.getElementById("sentimentBarWrap");
  const bullets = document.getElementById("sentimentBullets");
  const kwCloud = document.getElementById("keywordCloud");
  const reqList = document.getElementById("audienceRequestsList");
  const painList = document.getElementById("painPointsList");

  if (!sent || !sent.total_comments) {
    badge.textContent = "Belum ada komentar";
    barWrap.innerHTML = `<p class="muted">Tarik komentar via YouTube Data API Key atau tempel komentar manual di atas.</p>`;
    bullets.innerHTML = "";
    kwCloud.innerHTML = "";
    reqList.innerHTML = `<p class="muted">Belum ada data.</p>`;
    painList.innerHTML = `<p class="muted">Belum ada data.</p>`;
    return;
  }

  const p = sent.percentages;
  const nss = sent.net_sentiment_score;
  badge.textContent = `Net Sentiment: ${nss >= 0 ? "+" : ""}${nss} (${sent.total_comments} komentar)`;

  barWrap.innerHTML = `
    <div class="sentiment-stacked">
      <div class="seg-pos" style="width:${p.Positif}%"></div>
      <div class="seg-neu" style="width:${p.Netral}%"></div>
      <div class="seg-neg" style="width:${p.Negatif}%"></div>
    </div>
    <div class="sentiment-legend">
      <span style="color:#059669">● Positif: ${p.Positif}% (${sent.counts.Positif})</span>
      <span style="color:#64748b">● Netral: ${p.Netral}% (${sent.counts.Netral})</span>
      <span style="color:#dc2626">● Negatif: ${p.Negatif}% (${sent.counts.Negatif})</span>
    </div>
  `;

  bullets.innerHTML = (sent.summary_bullets || []).map((b) => `<li>${esc(b)}</li>`).join("");
  kwCloud.innerHTML = (sent.top_keywords || [])
    .map((k) => `<span class="kw-chip">#${esc(k.word)} (${k.count})</span>`)
    .join("");

  const renderFeed = (items, emptyText) =>
    items.length
      ? items
          .map(
            (c) => `
          <div class="comment-item">
            <div>"${esc(c.text)}"</div>
            <div class="comment-meta">${esc(c.author)} · ${esc(c.video_title || c.ip_name)} · 👍 ${c.likes} · <strong>${esc(c.sentiment)}</strong></div>
          </div>`
          )
          .join("")
      : `<p class="muted">${emptyText}</p>`;

  reqList.innerHTML = renderFeed(sent.audience_requests || [], "Belum terdeteksi komentar request sekuel/topik.");
  painList.innerHTML = renderFeed(sent.pain_points || [], "Tidak ada keluhan teknis menonjol.");
}

function renderCompetitors(comp) {
  const chCards = document.getElementById("compChannelCards");
  const tbody = document.getElementById("compOutliersBody");
  const hooksEl = document.getElementById("compHooksList");

  if (!comp || !comp.channels || !comp.channels.length) {
    chCards.innerHTML = "";
    tbody.innerHTML = `<tr><td colspan="5" class="muted" style="text-align:center;padding:24px;">Masukkan YouTube API Key &amp; handle kanal serupa, atau klik "Muat Demo Kompetitor".</td></tr>`;
    hooksEl.innerHTML = `<p class="muted">Belum ada data kompetitor.</p>`;
    return;
  }

  chCards.innerHTML = comp.channels
    .map(
      (c) => `
      <div class="ip-card">
        <div class="ip-card-top">
          <h3>${esc(c.channel_title)}</h3>
          <span class="badge badge-neutral">${fmtCompact(c.subscribers)} subs</span>
        </div>
        <div class="ip-metrics-mini">
          <div><div class="mini-stat-label">Median Views</div><div class="mini-stat-val">${fmtCompact(c.median_views)}</div></div>
          <div><div class="mini-stat-label">Avg Eng %</div><div class="mini-stat-val">${c.avg_engagement_pct}%</div></div>
          <div><div class="mini-stat-label">Top Outlier</div><div class="mini-stat-val">${c.top_outlier_score}x</div></div>
        </div>
        <div class="ip-top-winner">🔥 ${esc(c.top_outlier_video)}</div>
      </div>`
    )
    .join("");

  tbody.innerHTML = (comp.top_outliers || [])
    .map(
      (v) => `
      <tr>
        <td>
          <div class="video-title-cell">${esc(v.title)}</div>
          <div class="video-meta-sub">${esc(v.channel_title)} · ${esc(v.publish_date)}</div>
        </td>
        <td><span class="outlier-pill ${outlierClass(v.outlier_score)}">${v.outlier_score}x</span></td>
        <td class="num"><strong>${fmtCompact(v.views)}</strong></td>
        <td class="num">${v.engagement_rate_pct}%</td>
        <td><span class="badge badge-neutral">${esc(v.format_type)}</span></td>
      </tr>`
    )
    .join("");

  const hooks = comp.winning_hook_patterns || [];
  const maxHits = Math.max(...hooks.map((h) => h.outlier_hits), 1);
  hooksEl.innerHTML = hooks.length
    ? hooks
        .map((h) => {
          const w = Math.min((h.outlier_hits / maxHits) * 100, 100);
          return `
            <div class="bar-row">
              <div class="bar-top">
                <span><strong>${esc(h.label)}</strong></span>
                <span><strong>${h.outlier_hits} hits</strong> <span class="muted">(avg ${h.avg_outlier}x)</span></span>
              </div>
              <div class="bar-track"><div class="bar-fill bar-fill-green" style="width:${w}%"></div></div>
              <div class="muted" style="font-size:11.5px">Contoh: "${esc(h.example)}"</div>
            </div>`;
        })
        .join("")
    : `<p class="muted">Belum ada pola hook outlier terdeteksi.</p>`;
}

function renderMarkdownBrief(md, provider, model) {
  const out = document.getElementById("briefOutput");
  // Lightweight safe markdown-to-HTML converter for headings, lists, bold, italic, and tables
  const lines = esc(md).split("\n");
  let html = "";
  let inList = false;
  let inTable = false;

  const fmtInline = (s) =>
    s
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`(.+?)`/g, "<code>$1</code>");

  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i].trim();
    if (!ln) {
      if (inList) { html += "</ul>"; inList = false; }
      if (inTable) { html += "</tbody></table>"; inTable = false; }
      continue;
    }
    if (ln.startsWith("|") && ln.endsWith("|")) {
      if (/^\|[\s-:|]+\|$/.test(ln)) continue;
      const cells = ln.slice(1, -1).split("|").map((c) => c.trim());
      if (!inTable) {
        html += "<table><thead><tr>" + cells.map((c) => `<th>${fmtInline(c)}</th>`).join("") + "</tr></thead><tbody>";
        inTable = true;
      } else {
        html += "<tr>" + cells.map((c) => `<td>${fmtInline(c)}</td>`).join("") + "</tr>";
      }
      continue;
    }
    if (inTable) { html += "</tbody></table>"; inTable = false; }

    if (ln.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${fmtInline(ln.slice(4))}</h3>`;
    } else if (ln.startsWith("## ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${fmtInline(ln.slice(3))}</h2>`;
    } else if (ln.startsWith("# ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h1>${fmtInline(ln.slice(2))}</h1>`;
    } else if (ln.startsWith("- ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${fmtInline(ln.slice(2))}</li>`;
    } else if (ln.startsWith("&gt; ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<blockquote style="border-left:3px solid #2563eb;padding:6px 12px;background:#eff6ff;margin:8px 0;border-radius:6px">${fmtInline(ln.slice(5))}</blockquote>`;
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p style="margin:6px 0">${fmtInline(ln)}</p>`;
    }
  }
  if (inList) html += "</ul>";
  if (inTable) html += "</tbody></table>";

  const metaTag = provider
    ? `<div class="muted" style="margin-bottom:10px;font-size:12px">Sumber sintesis: <strong>${esc(provider)}</strong> (${esc(model || "")})</div>`
    : "";
  out.innerHTML = metaTag + html;
}

/* Wire UI Events */
function bindEvents() {
  // Navigation Tabs
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      state.activeTab = tab;
      document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
      document.getElementById("pageTitle").textContent = TAB_TITLES[tab] || "Murup Insights";
    });
  });

  // Matrix Filters
  document.getElementById("matrixSearch").addEventListener("input", () => renderMatrix(state.data.portfolio));
  document.getElementById("matrixSortBy")?.addEventListener("change", () => renderMatrix(state.data.portfolio));
  document.getElementById("matrixQuadrantFilter").addEventListener("change", () => renderMatrix(state.data.portfolio));

  // Retention Lab controls
  document.getElementById("retVideoSelect").addEventListener("change", (e) => {
    state.selectedRetIdx = Number(e.target.value);
    renderRetention(state.data.retention);
  });
  document.getElementById("retModeSelect").addEventListener("change", () => {
    renderRetentionCurve(state.data.retention);
  });

  const retFolderInput = document.getElementById("retFolderInput");
  const retFolderLabel = document.getElementById("retFolderLabel");
  retFolderInput.addEventListener("change", async (e) => {
    const files = Array.from(e.target.files || []).filter((f) => f.name.toLowerCase().endsWith(".csv"));
    if (!files.length) {
      state.pendingRetFiles = [];
      retFolderLabel.textContent = "⚠️ Tidak ditemukan file .csv di folder tersebut.";
      return;
    }
    retFolderLabel.textContent = `⏳ Membaca ${files.length} file CSV dari subfolder...`;
    const loaded = [];
    for (const f of files) {
      const content = await f.text();
      loaded.push({
        name: f.name,
        relative_path: f.webkitRelativePath || f.name,
        content,
      });
    }
    state.pendingRetFiles = loaded;
    const folderSet = new Set(
      loaded.map((x) => {
        const parts = x.relative_path.split("/");
        return parts.length >= 2 ? parts[parts.length - 2] : x.name;
      })
    );
    retFolderLabel.innerHTML = `✅ Siap upload: <strong>${folderSet.size} folder video</strong> (${loaded.length} file CSV)`;
  });

  document.getElementById("btnUploadRetFolder").addEventListener("click", async () => {
    const msg = document.getElementById("retUploadMsg");
    if (!state.pendingRetFiles.length) {
      msg.className = "form-msg error";
      msg.textContent = "Pilih folder retensi terlebih dahulu, atau klik 'Scan data/RETENTION DATA'.";
      return;
    }
    const ipName = document.getElementById("retIpName").value.trim() || "IP Account";
    const merge = document.getElementById("retMergeCheck").checked;
    msg.className = "form-msg";
    msg.textContent = `Mengirim ${state.pendingRetFiles.length} file CSV ke mesin analisis retensi...`;
    const res = await fetch("/api/upload-retention-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ip_name: ipName,
        replace_existing: !merge,
        files: state.pendingRetFiles,
      }),
    });
    const json = await res.json();
    if (!res.ok) {
      msg.className = "form-msg error";
      msg.textContent = json.error || "Gagal memproses folder retensi.";
      return;
    }
    state.data = json.state;
    state.selectedRetIdx = 0;
    renderAll();
    msg.className = "form-msg success";
    msg.textContent = `Berhasil menganalisis ${json.loaded_videos} folder video retensi untuk ${ipName}!`;
  });

  document.getElementById("btnScanLocalRetention").addEventListener("click", async () => {
    const msg = document.getElementById("retUploadMsg");
    const ipName = document.getElementById("retIpName").value.trim() || "Hudocs";
    const merge = document.getElementById("retMergeCheck").checked;
    msg.className = "form-msg";
    msg.textContent = "Memindai folder lokal data/RETENTION DATA...";
    const res = await fetch("/api/scan-local-retention", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ip_name: ipName, replace_existing: !merge }),
    });
    const json = await res.json();
    if (!res.ok) {
      msg.className = "form-msg error";
      msg.textContent = json.error || "Gagal memindai folder lokal.";
      return;
    }
    state.data = json.state;
    state.selectedRetIdx = 0;
    renderAll();
    msg.className = "form-msg success";
    msg.textContent = `Berhasil memuat ${json.loaded_videos} video dari ${json.folder_path}!`;
  });

  // Upload Modal
  const modal = document.getElementById("uploadModal");
  const openModal = () => {
    document.getElementById("uploadMsg").textContent = "";
    modal.classList.remove("hidden");
  };
  const closeModal = () => modal.classList.add("hidden");

  document.getElementById("openUploadBtn").addEventListener("click", openModal);
  document.getElementById("bannerUploadBtn").addEventListener("click", openModal);
  document.getElementById("closeUploadModal").addEventListener("click", closeModal);
  document.getElementById("cancelUploadBtn").addEventListener("click", closeModal);

  const fileInput = document.getElementById("csvFileInput");
  const dropzone = document.getElementById("csvDropzone");
  const dropLabel = document.getElementById("dropzoneLabel");

  const handleFile = (file) => {
    if (!file) return;
    state.pendingFileName = file.name;
    const reader = new FileReader();
    reader.onload = (ev) => {
      state.pendingCsvText = ev.target.result || "";
      dropLabel.innerHTML = `✅ File siap: <strong>${esc(file.name)}</strong> (${Math.round(file.size / 1024)} KB)`;
    };
    reader.readAsText(file, "utf-8");
  };

  fileInput.addEventListener("change", (e) => handleFile(e.target.files[0]));
  dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    handleFile(e.dataTransfer.files[0]);
  });

  document.getElementById("confirmUploadBtn").addEventListener("click", async () => {
    const msg = document.getElementById("uploadMsg");
    const ipName = document.getElementById("uploadIpName").value.trim() || "IP Account 1";
    const platform = document.getElementById("uploadPlatform")?.value || "YouTube";
    const cutoffDate = document.getElementById("uploadCutoffDate")?.value.trim() || "";
    const windowDaysRaw = document.getElementById("uploadWindowDays")?.value.trim() || "";
    const windowDays = windowDaysRaw ? Number(windowDaysRaw) : null;
    const replaceDemo = document.getElementById("replaceDemoCheck").checked;
    if (!state.pendingCsvText) {
      msg.className = "form-msg error";
      msg.textContent = "Pilih file CSV terlebih dahulu.";
      return;
    }
    msg.className = "form-msg";
    msg.textContent = "Membersihkan & memproses CSV...";
    const res = await fetch("/api/upload-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ip_name: ipName,
        platform,
        cutoff_date: cutoffDate || null,
        window_days: windowDays,
        csv_text: state.pendingCsvText,
        replace_demo: replaceDemo,
      }),
    });
    const json = await res.json();
    if (!res.ok) {
      msg.className = "form-msg error";
      msg.textContent = json.error || "Gagal memproses CSV.";
      return;
    }
    state.selectedIp = "ALL";
    state.data = json.state;
    state.pendingCsvText = "";
    fileInput.value = "";
    dropLabel.innerHTML = `📂 Klik atau seret file <strong>Table data.csv</strong> ke sini`;
    renderAll();
    closeModal();
  });

  document.getElementById("btnClearAllData").addEventListener("click", async () => {
    const res = await fetch("/api/clear-data", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    state.data = await res.json();
    state.selectedIp = "ALL";
    renderAll();
    closeModal();
  });

  document.getElementById("btnLoadDemo").addEventListener("click", async () => {
    if (state.data && !state.data.is_demo && (state.data.ip_names || []).length > 0) {
      const ok = window.confirm(
        "Anda sedang memuat data IP asli perusahaan. Yakin ingin mengganti tampilan dengan Data Demo 2 IP? (File CSV asli Anda tetap tersimpan sebagai backup di data/uploads/)"
      );
      if (!ok) return;
    }
    const res = await fetch("/api/load-sample", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    state.data = await res.json();
    state.selectedIp = "ALL";
    renderAll();
  });

  // Sentiment actions
  document.getElementById("btnFetchYtComments").addEventListener("click", async () => {
    const apiKey = document.getElementById("ytApiKeySentiment").value.trim();
    const msg = document.getElementById("sentimentApiMsg");
    msg.className = "form-msg";
    msg.textContent = "Menarik komentar dari YouTube Data API...";
    const res = await fetch("/api/analyze-comments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "youtube_api", api_key: apiKey }),
    });
    const json = await res.json();
    if (!res.ok) {
      msg.className = "form-msg error";
      msg.textContent = json.error || "Gagal menarik komentar.";
      return;
    }
    state.data = json.state;
    renderAll();
    msg.className = "form-msg success";
    msg.textContent = `Berhasil menarik ${json.fetched_count} komentar.` + (json.warnings?.length ? ` (${json.warnings[0]})` : "");
  });

  document.getElementById("btnLoadSampleComments").addEventListener("click", async () => {
    const res = await fetch("/api/analyze-comments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "sample" }),
    });
    const json = await res.json();
    state.data = json.state;
    renderAll();
  });

  document.getElementById("btnAnalyzeManualComments").addEventListener("click", async () => {
    const text = document.getElementById("manualCommentsInput").value.trim();
    const msg = document.getElementById("sentimentApiMsg");
    if (!text) {
      msg.className = "form-msg error";
      msg.textContent = "Tempel minimal 1 komentar terlebih dahulu.";
      return;
    }
    const res = await fetch("/api/analyze-comments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "manual", text }),
    });
    const json = await res.json();
    if (res.ok) {
      state.data = json.state;
      renderAll();
      msg.className = "form-msg success";
      msg.textContent = `Berhasil menganalisis ${json.count} komentar manual.`;
    }
  });

  // Competitor actions
  document.getElementById("btnLoadSampleComp").addEventListener("click", async () => {
    const res = await fetch("/api/competitors", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "sample" }),
    });
    const json = await res.json();
    state.data = json.state;
    renderAll();
  });

  document.getElementById("btnScanCompetitors").addEventListener("click", async () => {
    const apiKey = document.getElementById("ytApiKeyComp").value.trim();
    const channels = document.getElementById("compChannelsInput").value.trim();
    const msg = document.getElementById("compApiMsg");
    msg.className = "form-msg";
    msg.textContent = "Memindai video & outlier kanal kompetitor...";
    const res = await fetch("/api/competitors", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "youtube_api", api_key: apiKey, channels }),
    });
    const json = await res.json();
    if (!res.ok) {
      msg.className = "form-msg error";
      msg.textContent = json.error || "Gagal memindai kanal kompetitor.";
      return;
    }
    state.data = json.state;
    renderAll();
    const warns = json.state.competitors?.warnings || [];
    msg.className = warns.length ? "form-msg error" : "form-msg success";
    msg.textContent = warns.length
      ? warns.join(" | ")
      : `Berhasil memindai ${json.state.competitors?.total_videos_scanned || 0} video kompetitor.`;
  });

  // Executive Brief actions
  document.getElementById("btnLocalBrief").addEventListener("click", async () => {
    const msg = document.getElementById("aiBriefMsg");
    msg.className = "form-msg";
    msg.textContent = "Menyusun Executive Brief lokal...";
    const res = await fetch("/api/ai-brief", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "local" }),
    });
    const json = await res.json();
    renderMarkdownBrief(json.report_markdown, json.provider, json.model);
    msg.className = "form-msg success";
    msg.textContent = "Executive Brief siap dipresentasikan!";
  });

  document.getElementById("btnGenerateAiBrief").addEventListener("click", async () => {
    const provider = document.getElementById("aiProvider").value;
    const apiKey = document.getElementById("aiApiKey").value.trim();
    const msg = document.getElementById("aiBriefMsg");
    if (!apiKey) {
      msg.className = "form-msg error";
      msg.textContent = "Masukkan Gemini atau OpenAI API Key, atau klik 'Buat Brief Lokal (Gratis)'.";
      return;
    }
    msg.className = "form-msg";
    msg.textContent = "Menghubungi AI untuk menyusun Executive Brief & 5 Ide Konten...";
    const res = await fetch("/api/ai-brief", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "ai", provider, api_key: apiKey }),
    });
    const json = await res.json();
    if (!res.ok) {
      msg.className = "form-msg error";
      msg.textContent = json.error || "Gagal menghasilkan brief AI.";
      return;
    }
    renderMarkdownBrief(json.report_markdown, json.provider, json.model);
    msg.className = "form-msg success";
    msg.textContent = `Executive Brief selesai dibuat dengan ${json.provider}!`;
  });

  document.getElementById("btnPrintBrief").addEventListener("click", () => window.print());
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  fetchState();
});
