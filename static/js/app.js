/* TruthLens AI — Full Interactive SPA Controller */
(() => {
  const state = {
    view: "dashboard",
    verifyTab: "screenshot",
    currentReport: null,
    dashboardData: null,
    historyData: { total: 0, items: [] },
    historyFilters: { search: "", verdict: "All", input_type: "all" },
    sourcesGuide: null,
    sourceFilter: "",
    pendingDeleteId: null,
    upload: {
      imageId: null,
      imageUrl: null,
      filename: null,
      dataUrl: null,
      platform: "WhatsApp",
      ocrText: "",
      ocrEngine: "manual",
      ocrConfidence: null,
      ocrStatus: "",
      ocrProgress: 0,
      ocrError: "",
      ocrRunning: false,
    },
    urlPreview: null,
    health: null,
    loadingTimer: null,
  };

  const VERDICT_META = {
    "Supported": { cls: "verdict-supported", color: "#10b981", icon: "✓" },
    "Refuted": { cls: "verdict-refuted", color: "#ef4444", icon: "✕" },
    "Partially Supported": { cls: "verdict-partially-supported", color: "#f59e0b", icon: "◐" },
    "Misleading": { cls: "verdict-misleading", color: "#f97316", icon: "!" },
    "Outdated Information": { cls: "verdict-outdated-information", color: "#a855f7", icon: "◷" },
    "Insufficient Evidence": { cls: "verdict-insufficient-evidence", color: "#94a3b8", icon: "?" },
  };

  const SAMPLE_CLAIMS = [
    {
      label: "Viral Forward (High Risk)",
      text: "URGENT BREAKING!! Forward this to 10 WhatsApp groups before it gets deleted!! My uncle who works in the government confirmed they are giving ₹15,000 free cash to every citizen today. Click the link to claim immediately!",
    },
    {
      label: "Science / Space Claim",
      text: "NASA's James Webb Space Telescope captured deep infrared images of distant galaxies formed shortly after the Big Bang and publicly released the scientific observations for peer review.",
    },
    {
      label: "Health Myth Example",
      text: "Miracle cure exposed: drinking boiled lemon water with baking soda completely cures diabetes and cancer in 7 days. All doctors agree but big pharma won't tell you!",
    },
  ];

  /* Helpers */
  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16);
      return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    } catch {
      return String(iso).slice(0, 16);
    }
  }

  function boldMd(str) {
    return esc(str).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }

  function verdictBadge(verdict, large = false) {
    const m = VERDICT_META[verdict] || VERDICT_META["Insufficient Evidence"];
    return `<span class="verdict-badge ${m.cls}${large ? " lg" : ""}">${m.icon} ${esc(verdict)}</span>`;
  }

  function credClass(score) {
    if (score >= 82) return "";
    if (score >= 60) return "mid";
    return "low";
  }

  function toast(message, type = "info") {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    document.getElementById("toastContainer").appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 3400);
  }

  function setLoading(show, title = "Investigating Claim Across Sources", subtitle = "Checking independent open news, fact-checking, and official sources...") {
    const modal = document.getElementById("loadingModal");
    document.getElementById("loadingTitle").textContent = title;
    document.getElementById("loadingSubtitle").textContent = subtitle;
    const steps = [...modal.querySelectorAll(".load-step")];
    if (state.loadingTimer) {
      clearInterval(state.loadingTimer);
      state.loadingTimer = null;
    }
    if (show) {
      modal.classList.remove("hidden");
      let idx = 0;
      const paint = () => {
        steps.forEach((s, i) => {
          s.classList.toggle("done", i < idx);
          s.classList.toggle("active", i === idx);
        });
      };
      paint();
      state.loadingTimer = setInterval(() => {
        if (idx < steps.length - 1) {
          idx += 1;
          paint();
        }
      }, 950);
    } else {
      modal.classList.add("hidden");
    }
  }

  function updateActiveNav() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      const nav = btn.dataset.nav;
      const tab = btn.dataset.tab;
      const active =
        (state.view === nav && (!tab || tab === state.verifyTab)) ||
        (state.view === "report" && nav === "history");
      btn.classList.toggle("active", active);
    });
  }

  function closeMobileSidebar() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebarOverlay").classList.remove("open");
  }

  /* Navigation */
  async function navigate(view, opts = {}) {
    state.view = view;
    if (opts.tab) state.verifyTab = opts.tab;
    closeMobileSidebar();
    updateActiveNav();
    window.scrollTo({ top: 0, behavior: "smooth" });

    if (view === "dashboard") {
      await loadDashboard();
    } else if (view === "verify") {
      renderVerify();
    } else if (view === "history") {
      await loadHistory();
    } else if (view === "sources") {
      await loadSourcesGuide();
    } else if (view === "report") {
      if (opts.id) {
        try {
          state.currentReport = await API.getInvestigation(opts.id);
        } catch (err) {
          toast(err.message, "error");
          return navigate("history");
        }
      }
      renderReport();
    }
  }

  /* Data Loaders */
  async function refreshBadgeCount() {
    try {
      const d = await API.dashboard();
      state.dashboardData = d;
      document.getElementById("historyCountBadge").textContent = d.total_investigations;
      return d;
    } catch {
      return null;
    }
  }

  async function loadDashboard() {
    const container = document.getElementById("viewContainer");
    if (!state.dashboardData) {
      container.innerHTML = `<div class="card empty-state">Loading dashboard analytics...</div>`;
    }
    try {
      state.dashboardData = await API.dashboard();
      document.getElementById("historyCountBadge").textContent = state.dashboardData.total_investigations;
      renderDashboard();
    } catch (err) {
      container.innerHTML = `<div class="info-banner error">Failed to load dashboard: ${esc(err.message)}</div>`;
    }
  }

  async function loadHistory() {
    try {
      state.historyData = await API.listInvestigations(state.historyFilters);
      renderHistory();
    } catch (err) {
      document.getElementById("viewContainer").innerHTML = `<div class="info-banner error">Failed to load history: ${esc(err.message)}</div>`;
    }
  }

  async function loadSourcesGuide() {
    if (!state.sourcesGuide) {
      try {
        state.sourcesGuide = await API.sourcesGuide();
      } catch (err) {
        toast(err.message, "error");
        return;
      }
    }
    renderSourcesGuide();
  }

  /* ================= DASHBOARD VIEW ================= */
  function renderDashboard() {
    const d = state.dashboardData || {
      total_investigations: 0,
      supported_count: 0,
      refuted_count: 0,
      misleading_count: 0,
      avg_confidence: 0,
      avg_independent_sources: 0,
      verdict_breakdown: {},
      activity_timeline: [],
      recent_activity: [],
    };
    const recentRows = d.recent_activity.length
      ? `
        <div class="activity-table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Claim / Report</th>
                <th>Type</th>
                <th>Verdict</th>
                <th>Sources</th>
                <th>Confidence</th>
                <th>Date</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${d.recent_activity.map((r) => `
                <tr>
                  <td>
                    <div class="claim-cell" data-open-report="${esc(r.id)}">${esc(r.title)}</div>
                    <div class="claim-sub">${esc((r.main_claim || "").slice(0, 95))}${(r.main_claim || "").length > 95 ? "..." : ""}</div>
                  </td>
                  <td><span class="type-pill">${esc(r.input_type)}</span></td>
                  <td>${verdictBadge(r.verdict)}</td>
                  <td class="mono">${r.independent_source_count}</td>
                  <td class="mono">${r.confidence_score}%</td>
                  <td class="muted text-sm">${fmtDate(r.created_at)}</td>
                  <td><button class="btn-ghost" data-open-report="${esc(r.id)}">Open →</button></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `
      : `
        <div class="empty-state">
          <div class="empty-icon">
            <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
          </div>
          <h3>No investigations yet</h3>
          <p class="muted text-sm">Upload a screenshot, paste a suspicious message, or submit a news article URL to start verifying.</p>
          <button class="btn-primary" style="margin-top:12px;" data-nav="verify" data-tab="text">Run First Verification</button>
        </div>
      `;

    document.getElementById("viewContainer").innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Misinformation <span class="gradient-text">Intelligence Dashboard</span></h1>
          <p class="page-subtitle">Evidence-first verification powered by independent open news, fact-checking, and official sources.</p>
        </div>
        <div class="header-actions">
          <button class="btn-secondary" data-nav="history">View History</button>
          <button class="btn-primary" data-nav="verify" data-tab="screenshot">+ New Investigation</button>
        </div>
      </div>

      <section class="kpi-grid">
        <div class="card kpi-card" style="--kpi-accent: linear-gradient(90deg, #3b82f6, #8b5cf6);">
          <div class="kpi-label">
            <span>Total Investigations</span>
            <span class="kpi-icon" style="color:#60a5fa;">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20V10"/><path d="M18 20V4"/><path d="M6 20v-4"/></svg>
            </span>
          </div>
          <div class="kpi-value">${d.total_investigations}</div>
          <div class="kpi-meta">Avg ${d.avg_independent_sources} independent sources/check</div>
        </div>
        <div class="card kpi-card" style="--kpi-accent: linear-gradient(90deg, #10b981, #34d399);">
          <div class="kpi-label">
            <span>Supported Claims</span>
            <span class="kpi-icon" style="color:#34d399;">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 6 9 17l-5-5"/></svg>
            </span>
          </div>
          <div class="kpi-value" style="color:#34d399;">${d.supported_count}</div>
          <div class="kpi-meta">Corroborated by trusted reporting</div>
        </div>
        <div class="card kpi-card" style="--kpi-accent: linear-gradient(90deg, #ef4444, #f87171);">
          <div class="kpi-label">
            <span>Refuted Claims</span>
            <span class="kpi-icon" style="color:#f87171;">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
            </span>
          </div>
          <div class="kpi-value" style="color:#f87171;">${d.refuted_count}</div>
          <div class="kpi-meta">Contradicted by independent evidence</div>
        </div>
        <div class="card kpi-card" style="--kpi-accent: linear-gradient(90deg, #f97316, #a855f7);">
          <div class="kpi-label">
            <span>Misleading Claims</span>
            <span class="kpi-icon" style="color:#fb923c;">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
            </span>
          </div>
          <div class="kpi-value" style="color:#fb923c;">${d.misleading_count}</div>
          <div class="kpi-meta">Missing context, exaggeration, or mixed facts</div>
        </div>
      </section>

      <section class="quick-grid">
        <button class="card card-hover quick-card" data-nav="verify" data-tab="screenshot">
          <div class="quick-icon">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="10" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>
          </div>
          <h3>Screenshot Verification</h3>
          <p>Upload WhatsApp, Instagram, Telegram, or web screenshots with drag-and-drop OCR and editable text extraction.</p>
          <span class="quick-link">Scan screenshot →</span>
        </button>

        <button class="card card-hover quick-card" data-nav="verify" data-tab="text">
          <div class="quick-icon" style="color:#a78bfa;">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/></svg>
          </div>
          <h3>Text &amp; Claim Verification</h3>
          <p>Paste forwarded messages or news snippets to extract key claims, score risk patterns, and cross-check sources.</p>
          <span class="quick-link">Verify text →</span>
        </button>

        <button class="card card-hover quick-card" data-nav="verify" data-tab="url">
          <div class="quick-icon" style="color:#22d3ee;">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>
          </div>
          <h3>News URL Verification</h3>
          <p>Submit any public news article URL to extract headlines, dates, and body text safely before cross-verification.</p>
          <span class="quick-link">Analyze URL →</span>
        </button>
      </section>

      <section class="charts-grid">
        <div class="card">
          <div class="section-head">
            <h3>7-Day Verification Activity</h3>
            <span class="muted text-xs">Blue/Purple = Total &nbsp;•&nbsp; Orange = Flagged</span>
          </div>
          ${Charts.renderActivityBars(d.activity_timeline)}
        </div>
        <div class="card">
          <div class="section-head">
            <h3>Verdict Distribution</h3>
            <span class="muted text-xs">Avg Conf: ${d.avg_confidence}%</span>
          </div>
          ${Charts.renderDonut(d.verdict_breakdown)}
        </div>
      </section>

      <section class="card">
        <div class="section-head">
          <h2>Recent Verification Activity</h2>
          <button class="btn-ghost" data-nav="history">View All →</button>
        </div>
        ${recentRows}
      </section>
    `;
  }

  /* ================= VERIFICATION STUDIO ================= */
  function renderVerify() {
    const tab = state.verifyTab;
    let bodyHtml = "";

    if (tab === "screenshot") {
      const u = state.upload;
      bodyHtml = `
        <div class="form-row" style="margin-bottom:14px;">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="platformSelect">Source Platform</label>
            <select id="platformSelect" class="select">
              ${["WhatsApp", "Instagram", "Facebook", "Telegram", "X / Twitter", "Website / News App", "YouTube", "Other"].map(
                (p) => `<option value="${p}" ${u.platform === p ? "selected" : ""}>${p}</option>`
              ).join("")}
            </select>
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label">OCR Mode (100% Free &amp; Open Source)</label>
            <div class="input" style="color:var(--text-secondary); font-size:12.5px;">
              ${state.health && state.health.local_tesseract_available
                ? "✓ Local server Tesseract OCR detected"
                : "Browser Tesseract.js OCR + manual edit fallback"}
            </div>
          </div>
        </div>

        <div class="dropzone" id="dropzone" role="button" tabindex="0">
          <input type="file" id="screenshotInput" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp" hidden />
          <div class="dropzone-icon">
            <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
          </div>
          <h3>${u.filename ? `Loaded: ${esc(u.filename)}` : "Drag & drop a screenshot here"}</h3>
          <p>Supports PNG, JPG, WEBP, GIF, BMP (up to 10 MB) — or click to browse files</p>
        </div>

        ${(u.imageUrl || u.dataUrl) ? `
          <div class="screenshot-split">
            <div class="preview-box">
              <div class="form-label" style="margin:0;">
                <span>Original Screenshot Preview</span>
                <button class="btn-ghost text-xs" id="clearScreenshotBtn">Remove</button>
              </div>
              <img class="preview-img" src="${esc(u.dataUrl || u.imageUrl)}" alt="Uploaded screenshot preview" />
              <div class="muted text-xs" style="display:flex; justify-content:space-between; gap:8px;">
                <span>Platform: ${esc(u.platform)}</span>
                ${u.ocrConfidence !== null ? `<span>OCR Conf: ${u.ocrConfidence}%</span>` : ""}
              </div>
              <button class="btn-secondary" id="rerunOcrBtn" ${u.ocrRunning ? "disabled" : ""}>
                ${u.ocrRunning ? "Running OCR..." : "Re-run Free Browser OCR"}
              </button>
            </div>

            <div>
              ${u.ocrRunning ? `
                <div class="ocr-progress">
                  <div style="display:flex; justify-content:space-between; font-size:12.5px; font-weight:600;">
                    <span>${esc(u.ocrStatus || "Extracting text...")}</span>
                    <span>${u.ocrProgress}%</span>
                  </div>
                  <div class="progress-bar-track"><div class="progress-bar-fill" style="width:${u.ocrProgress}%"></div></div>
                </div>
              ` : ""}

              ${u.ocrError ? `
                <div class="info-banner warn">
                  <span>⚠</span>
                  <div>
                    <strong>OCR Notice:</strong> ${esc(u.ocrError)}
                    You can type or paste the text visible in the screenshot below and click <strong>Start Verification</strong>.
                  </div>
                </div>
              ` : ""}

              <div class="form-group">
                <label class="form-label" for="ocrTextarea">
                  <span>Extracted Text (Edit if needed before verifying)</span>
                  <span class="muted text-xs">Engine: ${esc(u.ocrEngine)}</span>
                </label>
                <textarea id="ocrTextarea" class="textarea" placeholder="Extracted text will appear here. You can fix typos or paste text directly from the screenshot...">${esc(u.ocrText)}</textarea>
              </div>

              <div style="display:flex; justify-content:flex-end; gap:10px; flex-wrap:wrap;">
                <button class="btn-primary" id="verifyScreenshotBtn">Verify Extracted Claim →</button>
              </div>
            </div>
          </div>
        ` : `
          <div class="info-banner" style="margin-top:18px; margin-bottom:0;">
            <span>ℹ</span>
            <div>
              <strong>Privacy &amp; Accuracy Note:</strong> Uploaded screenshots are stored locally on your machine.
              Text is extracted using free open-source OCR (local Tesseract if installed, or browser-side Tesseract.js),
              and you can always review and fix extracted words before investigating across independent sources.
            </div>
          </div>
        `}
      `;
    } else if (tab === "text") {
      bodyHtml = `
        <div class="form-row">
          <div class="form-group">
            <label class="form-label" for="textTitleInput">Optional Headline / Subject</label>
            <input id="textTitleInput" class="input" type="text" placeholder="e.g., Viral WhatsApp message about new policy" />
          </div>
          <div class="form-group">
            <label class="form-label" for="textSourceInput">Where did you see it?</label>
            <input id="textSourceInput" class="input" type="text" placeholder="e.g., WhatsApp forward, News feed, Friend" />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="claimTextInput">
            <span>Paste News Text, Message, or Claim</span>
            <span class="muted text-xs" id="textCharCount">0 characters</span>
          </label>
          <textarea id="claimTextInput" class="textarea" style="min-height:190px;" placeholder="Paste the full message, headline, social post, or news paragraph here. TruthLens AI will automatically identify the most important factual claim(s), check linguistic risk patterns, and search multiple independent sources..."></textarea>
          <div class="sample-chips">
            <span class="muted text-xs" style="align-self:center;">Try sample:</span>
            ${SAMPLE_CLAIMS.map((s, i) => `<button type="button" class="chip-btn" data-sample="${i}">${esc(s.label)}</button>`).join("")}
          </div>
        </div>
        <div style="display:flex; justify-content:flex-end; gap:10px;">
          <button class="btn-secondary" id="clearTextBtn">Clear</button>
          <button class="btn-primary" id="verifyTextBtn">Investigate Claim →</button>
        </div>
      `;
    } else {
      bodyHtml = `
        <div class="form-group">
          <label class="form-label" for="articleUrlInput">Public News Article URL</label>
          <div style="display:flex; gap:10px; flex-wrap:wrap;">
            <input id="articleUrlInput" class="input" style="flex:1; min-width:240px;" type="url" placeholder="https://www.reuters.com/world/..." value="${esc(state.urlPreview ? state.urlPreview.url : "")}" />
            <button class="btn-secondary" id="previewUrlBtn">Preview Extraction</button>
            <button class="btn-primary" id="verifyUrlBtn">Extract &amp; Verify →</button>
          </div>
        </div>

        <div id="urlErrorBox"></div>

        ${state.urlPreview ? `
          <div class="evidence-card" style="margin-top:16px;">
            <div class="ev-top">
              <span class="ev-source">${esc(state.urlPreview.site_name)}</span>
              <span class="cred-chip ${credClass(state.urlPreview.credibility.credibility_score)}">
                ${esc(state.urlPreview.credibility.credibility_tier)} • ${state.urlPreview.credibility.credibility_score}/100
              </span>
            </div>
            <h3 style="margin:6px 0;">${esc(state.urlPreview.title)}</h3>
            <div class="muted text-xs" style="margin-bottom:10px;">
              ${state.urlPreview.published_date ? `Published: ${esc(state.urlPreview.published_date)} • ` : ""}
              ${state.urlPreview.author ? `By ${esc(state.urlPreview.author)} • ` : ""}
              ${state.urlPreview.word_count} words extracted
            </div>
            <p class="muted text-sm" style="max-height:160px; overflow:auto; white-space:pre-line; margin:0;">${esc(state.urlPreview.content.slice(0, 1200))}${state.urlPreview.content.length > 1200 ? "..." : ""}</p>
          </div>
        ` : `
          <div class="info-banner" style="margin-top:16px; margin-bottom:0;">
            <span>🔒</span>
            <div>
              <strong>Safe Extraction:</strong> TruthLens AI blocks private/internal IP addresses (SSRF protection) and respects site restrictions.
              If a publisher uses a paywall or blocks automated requests, we will show a clear error so you can paste the article text in the <strong>Text / Message</strong> tab.
            </div>
          </div>
        `}
      `;
    }

    document.getElementById("viewContainer").innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Verification <span class="gradient-text">Studio</span></h1>
          <p class="page-subtitle">Submit a screenshot, text claim, or article URL for evidence-based multi-source investigation.</p>
        </div>
      </div>

      <div class="tabs-bar" role="tablist">
        <button class="tab-btn ${tab === "screenshot" ? "active" : ""}" data-verify-tab="screenshot" role="tab">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="10" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>
          Screenshot Upload
        </button>
        <button class="tab-btn ${tab === "text" ? "active" : ""}" data-verify-tab="text" role="tab">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
          Text / Message
        </button>
        <button class="tab-btn ${tab === "url" ? "active" : ""}" data-verify-tab="url" role="tab">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>
          Article URL
        </button>
      </div>

      <div class="card">${bodyHtml}</div>
    `;

    bindVerifyEvents();
  }

  function bindVerifyEvents() {
    document.querySelectorAll("[data-verify-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.verifyTab = btn.dataset.verifyTab;
        updateActiveNav();
        renderVerify();
      });
    });

    if (state.verifyTab === "screenshot") {
      const dropzone = document.getElementById("dropzone");
      const fileInput = document.getElementById("screenshotInput");
      const platformSel = document.getElementById("platformSelect");

      if (platformSel) {
        platformSel.addEventListener("change", (e) => { state.upload.platform = e.target.value; });
      }
      if (dropzone && fileInput) {
        dropzone.addEventListener("click", () => fileInput.click());
        dropzone.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") fileInput.click();
        });
        fileInput.addEventListener("change", (e) => {
          if (e.target.files && e.target.files[0]) handleScreenshotFile(e.target.files[0]);
        });
        ["dragenter", "dragover"].forEach((ev) =>
          dropzone.addEventListener(ev, (e) => {
            e.preventDefault();
            dropzone.classList.add("drag-over");
          })
        );
        ["dragleave", "drop"].forEach((ev) =>
          dropzone.addEventListener(ev, (e) => {
            e.preventDefault();
            dropzone.classList.remove("drag-over");
          })
        );
        dropzone.addEventListener("drop", (e) => {
          const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
          if (f) handleScreenshotFile(f);
        });
      }

      const ocrTa = document.getElementById("ocrTextarea");
      if (ocrTa) ocrTa.addEventListener("input", (e) => { state.upload.ocrText = e.target.value; });

      const clearBtn = document.getElementById("clearScreenshotBtn");
      if (clearBtn) {
        clearBtn.addEventListener("click", () => {
          state.upload = {
            imageId: null, imageUrl: null, filename: null, dataUrl: null,
            platform: state.upload.platform, ocrText: "", ocrEngine: "manual",
            ocrConfidence: null, ocrStatus: "", ocrProgress: 0, ocrError: "", ocrRunning: false,
          };
          renderVerify();
        });
      }

      const rerunBtn = document.getElementById("rerunOcrBtn");
      if (rerunBtn) rerunBtn.addEventListener("click", () => runBrowserOcr());

      const verifyBtn = document.getElementById("verifyScreenshotBtn");
      if (verifyBtn) {
        verifyBtn.addEventListener("click", async () => {
          const txt = (state.upload.ocrText || "").trim();
          if (txt.length < 3) {
            return toast("Please extract or enter text from the screenshot first.", "error");
          }
          setLoading(true, "Verifying Screenshot Claim", "Investigating extracted text across multiple independent sources...");
          try {
            const report = await API.verifyScreenshot({
              extracted_text: txt,
              image_id: state.upload.imageId,
              image_filename: state.upload.filename,
              source_platform: state.upload.platform,
              ocr_engine: state.upload.ocrEngine,
              ocr_confidence: state.upload.ocrConfidence,
            });
            state.currentReport = report;
            await refreshBadgeCount();
            toast("Verification complete!", "success");
            navigate("report");
          } catch (err) {
            toast(err.message, "error");
          } finally {
            setLoading(false);
          }
        });
      }
    }

    if (state.verifyTab === "text") {
      const ta = document.getElementById("claimTextInput");
      const counter = document.getElementById("textCharCount");
      const updateCount = () => { counter.textContent = `${ta.value.length} characters`; };
      ta.addEventListener("input", updateCount);

      document.querySelectorAll("[data-sample]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const s = SAMPLE_CLAIMS[Number(btn.dataset.sample)];
          ta.value = s.text;
          document.getElementById("textTitleInput").value = s.label;
          updateCount();
        });
      });

      document.getElementById("clearTextBtn").addEventListener("click", () => {
        ta.value = "";
        document.getElementById("textTitleInput").value = "";
        document.getElementById("textSourceInput").value = "";
        updateCount();
      });

      document.getElementById("verifyTextBtn").addEventListener("click", async () => {
        const text = ta.value.trim();
        if (text.length < 5) return toast("Please enter at least 5 characters to verify.", "error");
        setLoading(true, "Investigating Text Claim", "Extracting factual claims and cross-referencing independent sources...");
        try {
          const report = await API.verifyText({
            text,
            title: document.getElementById("textTitleInput").value.trim() || null,
            source_label: document.getElementById("textSourceInput").value.trim() || "Direct Text Paste",
          });
          state.currentReport = report;
          await refreshBadgeCount();
          toast("Verification complete!", "success");
          navigate("report");
        } catch (err) {
          toast(err.message, "error");
        } finally {
          setLoading(false);
        }
      });
    }

    if (state.verifyTab === "url") {
      const urlInput = document.getElementById("articleUrlInput");
      const errBox = document.getElementById("urlErrorBox");

      document.getElementById("previewUrlBtn").addEventListener("click", async () => {
        const url = urlInput.value.trim();
        if (!url) return toast("Please enter a valid article URL.", "error");
        errBox.innerHTML = "";
        setLoading(true, "Extracting Article Content", "Safely fetching headline, date, author, and main text...");
        try {
          state.urlPreview = await API.extractUrl(url);
          toast("Article extracted successfully.", "success");
          renderVerify();
        } catch (err) {
          errBox.innerHTML = `<div class="info-banner error"><span>✕</span><div>${esc(err.message)}</div></div>`;
        } finally {
          setLoading(false);
        }
      });

      document.getElementById("verifyUrlBtn").addEventListener("click", async () => {
        const url = urlInput.value.trim();
        if (!url) return toast("Please enter a valid article URL.", "error");
        errBox.innerHTML = "";
        setLoading(true, "Analyzing & Verifying Article", "Extracting claims and cross-checking against independent sources...");
        try {
          const report = await API.verifyUrl(url);
          state.currentReport = report;
          state.urlPreview = null;
          await refreshBadgeCount();
          toast("URL verification complete!", "success");
          navigate("report");
        } catch (err) {
          errBox.innerHTML = `<div class="info-banner error"><span>✕</span><div>${esc(err.message)}</div></div>`;
          toast(err.message, "error");
        } finally {
          setLoading(false);
        }
      });
    }
  }

  async function handleScreenshotFile(file) {
    if (!file.type.startsWith("image/")) {
      return toast("Please upload a valid image file (PNG, JPG, WEBP, GIF, BMP).", "error");
    }
    if (file.size > 10 * 1024 * 1024) {
      return toast("Screenshot must be 10 MB or smaller.", "error");
    }

    const reader = new FileReader();
    reader.onload = async (ev) => {
      const dataUrl = ev.target.result;
      state.upload = {
        ...state.upload,
        imageId: null,
        imageUrl: null,
        filename: file.name,
        dataUrl,
        ocrText: "",
        ocrError: "",
        ocrConfidence: null,
        ocrStatus: "Uploading screenshot...",
        ocrProgress: 10,
        ocrRunning: true,
      };
      renderVerify();

      try {
        const up = await API.uploadImage({
          filename: file.name,
          data_url: dataUrl,
          platform: state.upload.platform,
        });
        state.upload.imageId = up.image_id;
        state.upload.imageUrl = up.image_url;

        if (up.server_ocr_text) {
          state.upload.ocrText = up.server_ocr_text;
          state.upload.ocrEngine = "local-server-tesseract";
          state.upload.ocrRunning = false;
          toast("Text extracted via local Tesseract OCR!", "success");
          renderVerify();
        } else {
          await runBrowserOcr();
        }
      } catch (err) {
        state.upload.ocrRunning = false;
        state.upload.ocrError = err.message;
        renderVerify();
        toast(err.message, "error");
      }
    };
    reader.readAsDataURL(file);
  }

  async function runBrowserOcr() {
    if (!state.upload.dataUrl && !state.upload.imageUrl) return;
    state.upload.ocrRunning = true;
    state.upload.ocrError = "";
    state.upload.ocrStatus = "Loading free Tesseract.js OCR engine...";
    state.upload.ocrProgress = 5;
    renderVerify();

    try {
      const res = await OCR.extractText(state.upload.dataUrl || state.upload.imageUrl, (status, pct) => {
        state.upload.ocrStatus = status;
        state.upload.ocrProgress = pct;
        const bar = document.querySelector(".progress-bar-fill");
        const label = document.querySelector(".ocr-progress span");
        if (bar) bar.style.width = `${pct}%`;
        if (label) label.textContent = status;
      });
      state.upload.ocrText = res.text;
      state.upload.ocrConfidence = res.confidence;
      state.upload.ocrEngine = res.engine;
      state.upload.ocrRunning = false;
      if (!res.text) {
        state.upload.ocrError = "OCR completed but no readable text was detected. Try typing or pasting the text manually.";
      } else {
        toast("OCR extraction complete! Review and edit before verifying.", "success");
      }
    } catch (err) {
      state.upload.ocrRunning = false;
      state.upload.ocrEngine = "manual-entry";
      state.upload.ocrError = err.message;
    }
    renderVerify();
  }

  /* ================= REPORT VIEW ================= */
  function renderEvidenceCards(items, emptyMsg) {
    if (!items || !items.length) {
      return `<div class="muted text-sm" style="padding:12px 0;">${esc(emptyMsg)}</div>`;
    }
    return items.map((s) => `
      <div class="evidence-card">
        <div class="ev-top">
          <span class="ev-source">${esc(s.source_name)}</span>
          <span class="ev-date">${s.published_date ? esc(s.published_date) : "Date unavailable"}</span>
        </div>
        <a class="ev-title" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title)} ↗</a>
        ${s.snippet ? `<p class="ev-snippet">${esc(s.snippet)}</p>` : ""}
        <div class="ev-tags">
          <span class="cred-chip ${credClass(s.credibility_score)}">${esc(s.credibility_tier)} • ${s.credibility_score}/100</span>
          <span class="type-pill" style="text-transform:none;">${esc(s.connector)}</span>
          ${s.duplicate_count > 0 ? `<span class="dup-chip">Consolidated ${s.duplicate_count} syndicated cop${s.duplicate_count === 1 ? "y" : "ies"}</span>` : ""}
        </div>
        <div class="muted text-xs" style="margin-top:6px;">${esc(s.stance_reason)}</div>
      </div>
    `).join("");
  }

  function renderReport() {
    const r = state.currentReport;
    if (!r) {
      return navigate("dashboard");
    }
    const vm = VERDICT_META[r.verdict] || VERDICT_META["Insufficient Evidence"];
    const riskColor = r.risk_score >= 55 ? "#ef4444" : r.risk_score >= 30 ? "#f59e0b" : "#10b981";
    const offlineMode = r.verification_mode !== "live-free-sources";

    document.getElementById("viewContainer").innerHTML = `
      <div class="page-header no-print">
        <div>
          <button class="btn-ghost" data-nav="history" style="padding-left:0; margin-bottom:4px;">← Back to History</button>
          <h1 class="page-title">Verification <span class="gradient-text">Report</span></h1>
        </div>
        <div class="header-actions">
          <button class="btn-secondary" id="copyReportBtn">Copy Report</button>
          <button class="btn-secondary" id="printReportBtn">Print View</button>
          <a class="btn-primary" href="${API.pdfUrl(r.id)}" target="_blank" rel="noopener">Download PDF</a>
          <button class="btn-danger" data-delete-id="${esc(r.id)}">Delete</button>
        </div>
      </div>

      ${offlineMode ? `
        <div class="info-banner warn">
          <span>⚠</span>
          <div>
            <strong>Limited Connectivity Mode:</strong> External live source feeds were unreachable during this check.
            TruthLens AI <strong>never fabricates sources or URLs</strong> — the verdict is honestly set to <strong>${esc(r.verdict)}</strong>.
            Linguistic risk analysis below is a secondary heuristic signal only.
          </div>
        </div>
      ` : ""}

      <section class="card report-hero" style="--hero-accent:${vm.color};">
        <div>
          <div class="report-meta-row">
            ${verdictBadge(r.verdict, true)}
            <span class="type-pill">${esc(r.input_type)}</span>
            <span class="muted text-xs">${fmtDate(r.created_at)}</span>
            <span class="muted text-xs mono">ID: ${esc(r.id)}</span>
          </div>
          <h2 class="report-title">${esc(r.title)}</h2>
          <p class="muted text-sm" style="margin:0;">${esc(r.ai_summary)}</p>
          <div class="report-claim-box">
            <div class="text-xs muted" style="font-weight:700; text-transform:uppercase; letter-spacing:0.06em; margin-bottom:4px;">Main Claim Investigated</div>
            <div style="font-weight:600; font-size:14.5px;">${esc(r.main_claim)}</div>
            ${r.source_url ? `<div class="text-xs" style="margin-top:6px;">Submitted URL: <a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">${esc(r.source_url)} ↗</a></div>` : ""}
          </div>
        </div>
        <div>
          ${Charts.renderGauge(r.confidence_score, "Confidence", vm.color)}
          <div class="text-xs muted" style="text-align:center; max-width:140px; margin:4px auto 0;">${esc(r.confidence_label)}</div>
        </div>
      </section>

      <section class="report-stats-strip">
        <div class="mini-stat">
          <div class="label">Independent Sources</div>
          <div class="val" style="color:#60a5fa;">${r.independent_source_count}</div>
          <div class="text-xs muted">${r.duplicate_cluster_count} duplicate(s) merged</div>
        </div>
        <div class="mini-stat">
          <div class="label">Supporting Evidence</div>
          <div class="val" style="color:#34d399;">${r.supporting_evidence.length}</div>
          <div class="text-xs muted">Independent clusters</div>
        </div>
        <div class="mini-stat">
          <div class="label">Contradicting Evidence</div>
          <div class="val" style="color:#f87171;">${r.contradicting_evidence.length}</div>
          <div class="text-xs muted">Refuting / debunking</div>
        </div>
        <div class="mini-stat">
          <div class="label">Linguistic Risk Score</div>
          <div class="val" style="color:${riskColor};">${r.risk_score}<span class="muted text-sm">/100</span></div>
          <div class="text-xs muted">Heuristic model signal</div>
        </div>
      </section>

      <section class="report-grid-2">
        <div class="card">
          <div class="section-head">
            <h3>✓ Verified Evidence Assessment</h3>
            <span class="type-pill">Evidence-Based</span>
          </div>
          <p style="margin-top:0;">${boldMd(r.evidence_based_explanation)}</p>
          <div class="info-banner" style="margin-bottom:0;">
            <span>ℹ</span>
            <div><strong>Reliability Indicator:</strong> ${esc(r.reliability_note)}</div>
          </div>
        </div>

        <div class="card">
          <div class="section-head">
            <h3>AI &amp; Heuristic Risk Analysis</h3>
            <span class="type-pill" style="background:rgba(139,92,246,0.16); color:#c4b5fd; border-color:rgba(139,92,246,0.35);">Model Prediction</span>
          </div>
          <p class="muted text-sm" style="margin-top:0;">${esc(r.model_analysis_notes)}</p>
          ${r.risk_signals && r.risk_signals.length ? r.risk_signals.map((sig) => `
            <div class="signal-card">
              <span class="sev-badge sev-${esc(sig.severity)}">${esc(sig.severity)}</span>
              <div>
                <div style="font-weight:700; font-size:13px;">${esc(sig.label)}</div>
                <div class="muted text-xs">${esc(sig.detail)}</div>
                ${sig.matched_examples && sig.matched_examples.length ? `<div class="text-xs mono" style="color:#a78bfa; margin-top:3px;">Matched: ${esc(sig.matched_examples.join(" • "))}</div>` : ""}
              </div>
            </div>
          `).join("") : `<div class="muted text-sm">No manipulation or sensationalism framing triggers detected.</div>`}
        </div>
      </section>

      <section class="report-grid-2">
        <div class="card">
          <div class="evidence-col-head">
            <h3 style="margin:0; color:#34d399;">Supporting Evidence</h3>
            <span class="nav-badge" style="background:var(--supported-bg); color:#34d399;">${r.supporting_evidence.length}</span>
          </div>
          ${renderEvidenceCards(r.supporting_evidence, "No independent supporting reports retrieved.")}
        </div>

        <div class="card">
          <div class="evidence-col-head">
            <h3 style="margin:0; color:#f87171;">Contradicting Evidence</h3>
            <span class="nav-badge" style="background:var(--refuted-bg); color:#f87171;">${r.contradicting_evidence.length}</span>
          </div>
          ${renderEvidenceCards(r.contradicting_evidence, "No independent contradicting reports retrieved.")}
        </div>
      </section>

      ${r.context_evidence && r.context_evidence.length ? `
        <section class="card" style="margin-bottom:18px;">
          <div class="evidence-col-head">
            <h3 style="margin:0; color:#c084fc;">Related Context &amp; Outdated / Nuance Indicators</h3>
            <span class="nav-badge">${r.context_evidence.length}</span>
          </div>
          ${renderEvidenceCards(r.context_evidence, "")}
        </section>
      ` : ""}

      <section class="report-grid-2">
        <div class="card">
          <div class="section-head"><h3>Extracted Text &amp; Identified Claims</h3></div>
          ${r.image_url ? `
            <div class="preview-box" style="margin-bottom:14px;">
              <div class="text-xs muted" style="font-weight:700;">ORIGINAL UPLOADED SCREENSHOT</div>
              <img class="preview-img" src="${esc(r.image_url)}" alt="Original uploaded screenshot" />
            </div>
          ` : ""}
          <div class="text-xs muted" style="font-weight:700; margin-bottom:6px;">EXTRACTED / SUBMITTED TEXT</div>
          <div style="background:rgba(7,11,20,0.6); border:1px solid var(--border); border-radius:10px; padding:12px; font-size:12.5px; white-space:pre-wrap; max-height:220px; overflow:auto; margin-bottom:14px;">${esc(r.extracted_text)}</div>
          ${r.extracted_claims && r.extracted_claims.length > 1 ? `
            <div class="text-xs muted" style="font-weight:700; margin-bottom:6px;">OTHER KEY CLAIMS DETECTED</div>
            <ul class="muted text-sm" style="margin:0; padding-left:18px;">
              ${r.extracted_claims.slice(1).map((c) => `<li style="margin-bottom:4px;">${esc(c.text)}</li>`).join("")}
            </ul>
          ` : ""}
        </div>

        <div class="card">
          <div class="section-head"><h3>Source Connector Status</h3><span class="muted text-xs">Live Transparency</span></div>
          <div class="connector-grid">
            ${(r.connector_statuses || []).map((c) => `
              <div class="connector-item">
                <div class="conn-head">
                  <span>${esc(c.name)}</span>
                  <span class="conn-${esc(c.status)}">${c.status === "ok" ? `✓ ${c.items_found}` : c.status === "empty" ? "0 hits" : "offline"}</span>
                </div>
                <div class="muted text-xs">${esc(c.message)} ${c.latency_ms ? `(${c.latency_ms}ms)` : ""}</div>
              </div>
            `).join("")}
          </div>
          <p class="muted text-xs" style="margin-top:14px; margin-bottom:0;">
            TruthLens AI queries free, keyless public endpoints and consolidates duplicate syndicated copies so reprints of the same wire story never inflate confirmation counts.
          </p>
        </div>
      </section>
    `;

    document.getElementById("copyReportBtn").addEventListener("click", async () => {
      const text = [
        `TruthLens AI — Verification Report (${r.id})`,
        `Date: ${r.created_at}`,
        `Title: ${r.title}`,
        `Main Claim: ${r.main_claim}`,
        `Verdict: ${r.verdict} (${r.confidence_score}% — ${r.confidence_label})`,
        `Independent Sources: ${r.independent_source_count} | Linguistic Risk: ${r.risk_score}/100`,
        ``,
        `Evidence-Based Assessment:`,
        r.evidence_based_explanation.replace(/\*\*/g, ""),
        ``,
        `Model / Heuristic Risk Notes:`,
        r.model_analysis_notes,
        ``,
        `Supporting Sources (${r.supporting_evidence.length}):`,
        ...(r.supporting_evidence.length ? r.supporting_evidence.map((s) => `- ${s.source_name} (${s.published_date || "n/a"}): ${s.title} | ${s.url}`) : ["- None"]),
        ``,
        `Contradicting Sources (${r.contradicting_evidence.length}):`,
        ...(r.contradicting_evidence.length ? r.contradicting_evidence.map((s) => `- ${s.source_name} (${s.published_date || "n/a"}): ${s.title} | ${s.url}`) : ["- None"]),
      ].join("\n");
      try {
        await navigator.clipboard.writeText(text);
        toast("Report copied to clipboard!", "success");
      } catch {
        toast("Could not access clipboard automatically.", "error");
      }
    });

    document.getElementById("printReportBtn").addEventListener("click", () => window.print());
  }

  /* ================= HISTORY VIEW ================= */
  function renderHistory() {
    const items = state.historyData.items || [];
    const verdicts = ["All", "Supported", "Refuted", "Partially Supported", "Misleading", "Outdated Information", "Insufficient Evidence"];

    document.getElementById("viewContainer").innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Investigation <span class="gradient-text">History</span></h1>
          <p class="page-subtitle">All saved verification reports persisted locally in SQLite (${state.historyData.total} matching).</p>
        </div>
        <button class="btn-primary" data-nav="verify" data-tab="screenshot">+ New Check</button>
      </div>

      <div class="card" style="margin-bottom:18px;">
        <div class="filter-bar" style="margin-bottom:0;">
          <input id="historySearch" class="input" type="search" placeholder="Search claims, titles, or sources..." value="${esc(state.historyFilters.search)}" />
          <select id="historyVerdictFilter" class="select">
            ${verdicts.map((v) => `<option value="${esc(v)}" ${state.historyFilters.verdict === v ? "selected" : ""}>${esc(v === "All" ? "All Verdicts" : v)}</option>`).join("")}
          </select>
          <select id="historyTypeFilter" class="select">
            <option value="all" ${state.historyFilters.input_type === "all" ? "selected" : ""}>All Input Types</option>
            <option value="screenshot" ${state.historyFilters.input_type === "screenshot" ? "selected" : ""}>Screenshots</option>
            <option value="text" ${state.historyFilters.input_type === "text" ? "selected" : ""}>Text / Messages</option>
            <option value="url" ${state.historyFilters.input_type === "url" ? "selected" : ""}>Article URLs</option>
          </select>
        </div>
      </div>

      <div class="card">
        ${items.length ? `
          <div class="activity-table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Claim / Report</th>
                  <th>Type</th>
                  <th>Verdict</th>
                  <th>Sources</th>
                  <th>Confidence</th>
                  <th>Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${items.map((r) => `
                  <tr>
                    <td>
                      <div class="claim-cell" data-open-report="${esc(r.id)}">${esc(r.title)}</div>
                      <div class="claim-sub">${esc((r.main_claim || "").slice(0, 100))}${(r.main_claim || "").length > 100 ? "..." : ""}</div>
                    </td>
                    <td><span class="type-pill">${esc(r.input_type)}</span></td>
                    <td>${verdictBadge(r.verdict)}</td>
                    <td class="mono">${r.independent_source_count}</td>
                    <td class="mono">${r.confidence_score}%</td>
                    <td class="muted text-sm">${fmtDate(r.created_at)}</td>
                    <td>
                      <div style="display:flex; gap:6px;">
                        <button class="btn-secondary" style="padding:6px 10px; font-size:12px;" data-open-report="${esc(r.id)}">Open</button>
                        <button class="btn-danger" style="padding:6px 10px; font-size:12px;" data-delete-id="${esc(r.id)}">Delete</button>
                      </div>
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : `
          <div class="empty-state">
            <div class="empty-icon">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 15"/></svg>
            </div>
            <h3>No matching investigations found</h3>
            <p class="muted text-sm">Try clearing your search filters or start a new verification.</p>
          </div>
        `}
      </div>
    `;

    let searchDebounce;
    document.getElementById("historySearch").addEventListener("input", (e) => {
      state.historyFilters.search = e.target.value;
      clearTimeout(searchDebounce);
      searchDebounce = setTimeout(() => loadHistory(), 260);
    });
    document.getElementById("historyVerdictFilter").addEventListener("change", (e) => {
      state.historyFilters.verdict = e.target.value;
      loadHistory();
    });
    document.getElementById("historyTypeFilter").addEventListener("change", (e) => {
      state.historyFilters.input_type = e.target.value;
      loadHistory();
    });
  }

  /* ================= SOURCES GUIDE VIEW ================= */
  function renderSourcesGuide() {
    const g = state.sourcesGuide || { sources: [], tiers: [] };
    const q = state.sourceFilter.trim().toLowerCase();
    const filtered = g.sources.filter(
      (s) => !q || s.name.toLowerCase().includes(q) || s.domain.toLowerCase().includes(q) || s.category.toLowerCase().includes(q)
    );

    document.getElementById("viewContainer").innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Source <span class="gradient-text">Credibility Guide</span></h1>
          <p class="page-subtitle">Transparent methodology explaining how TruthLens AI weights official, fact-checking, and news sources.</p>
        </div>
      </div>

      <section class="tier-grid">
        ${g.tiers.map((t) => `
          <div class="card" style="padding:16px;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
              <strong style="font-size:13.5px;">${esc(t.name)}</strong>
              <span class="cred-chip ${t.range.startsWith("25") ? "low" : t.range.startsWith("55") ? "mid" : ""}">${esc(t.range)}</span>
            </div>
            <p class="muted text-xs" style="margin:0;">${esc(t.description)}</p>
          </div>
        `).join("")}
      </section>

      <section class="card">
        <div class="section-head" style="flex-wrap:wrap;">
          <h2>Trusted Source Registry (${filtered.length})</h2>
          <input id="sourceSearchInput" class="input" style="max-width:280px;" type="search" placeholder="Filter by domain or category..." value="${esc(state.sourceFilter)}" />
        </div>
        <div class="source-chip-grid">
          ${filtered.map((s) => `
            <div class="source-guide-card">
              <div style="min-width:0;">
                <div style="font-weight:700; font-size:13.5px;">${esc(s.name)}</div>
                <div class="muted text-xs mono">${esc(s.domain)}</div>
                <div class="muted text-xs" style="margin-top:2px;">${esc(s.category)}</div>
              </div>
              <span class="cred-chip ${credClass(s.score)}" style="flex-shrink:0;">${s.score}/100</span>
            </div>
          `).join("")}
        </div>
      </section>
    `;

    document.getElementById("sourceSearchInput").addEventListener("input", (e) => {
      state.sourceFilter = e.target.value;
      renderSourcesGuide();
      const input = document.getElementById("sourceSearchInput");
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    });
  }

  /* Global Delegated Clicks */
  document.addEventListener("click", (e) => {
    const navEl = e.target.closest("[data-nav]");
    if (navEl) {
      e.preventDefault();
      navigate(navEl.dataset.nav, { tab: navEl.dataset.tab });
      return;
    }
    const openEl = e.target.closest("[data-open-report]");
    if (openEl) {
      e.preventDefault();
      navigate("report", { id: openEl.dataset.openReport });
      return;
    }
    const delEl = e.target.closest("[data-delete-id]");
    if (delEl) {
      e.preventDefault();
      state.pendingDeleteId = delEl.dataset.deleteId;
      document.getElementById("confirmModal").classList.remove("hidden");
    }
  });

  document.getElementById("confirmCancelBtn").addEventListener("click", () => {
    state.pendingDeleteId = null;
    document.getElementById("confirmModal").classList.add("hidden");
  });

  document.getElementById("confirmDeleteBtn").addEventListener("click", async () => {
    const id = state.pendingDeleteId;
    state.pendingDeleteId = null;
    document.getElementById("confirmModal").classList.add("hidden");
    if (!id) return;
    try {
      await API.deleteInvestigation(id);
      toast("Investigation deleted.", "success");
      await refreshBadgeCount();
      if (state.view === "report") navigate("history");
      else if (state.view === "history") await loadHistory();
      else await loadDashboard();
    } catch (err) {
      toast(err.message, "error");
    }
  });

  document.getElementById("mobileMenuBtn").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
    document.getElementById("sidebarOverlay").classList.toggle("open");
  });
  document.getElementById("sidebarOverlay").addEventListener("click", closeMobileSidebar);

  /* Boot */
  async function init() {
    try {
      state.health = await API.health();
      document.getElementById("engineStatusText").textContent = "Engine Online • Keyless";
    } catch {
      document.getElementById("engineStatusText").textContent = "Backend Unreachable";
    }
    await navigate("dashboard");
  }

  init();
})();
