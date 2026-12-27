/* Crisp, zero-dependency interactive SVG Charts for TruthLens AI */
const Charts = {
  VERDICT_COLORS: {
    "Supported": "#10b981",
    "Refuted": "#ef4444",
    "Partially Supported": "#f59e0b",
    "Misleading": "#f97316",
    "Outdated Information": "#a855f7",
    "Insufficient Evidence": "#64748b",
  },

  renderDonut(breakdown = {}) {
    const entries = Object.entries(breakdown).filter(([, v]) => v > 0);
    const total = entries.reduce((sum, [, v]) => sum + v, 0);
    const size = 166;
    const stroke = 20;
    const r = (size - stroke) / 2;
    const c = 2 * Math.PI * r;

    if (total === 0) {
      return `
        <div class="donut-layout">
          <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
            <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="rgba(148,163,184,0.14)" stroke-width="${stroke}"/>
            <text x="50%" y="48%" text-anchor="middle" fill="#f1f5f9" font-size="24" font-weight="800">0</text>
            <text x="50%" y="60%" text-anchor="middle" fill="#64748b" font-size="11" font-weight="600">CLAIMS</text>
          </svg>
          <div class="donut-legend muted text-sm">Run your first verification to populate verdict analytics.</div>
        </div>
      `;
    }

    let offset = 0;
    const segments = entries.map(([label, val]) => {
      const len = (val / total) * c;
      const color = this.VERDICT_COLORS[label] || "#64748b";
      const seg = `<circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none"
        stroke="${color}" stroke-width="${stroke}"
        stroke-dasharray="${len.toFixed(2)} ${(c - len).toFixed(2)}"
        stroke-dashoffset="${(-offset).toFixed(2)}"
        transform="rotate(-90 ${size/2} ${size/2})"
        style="transition: stroke-dasharray 0.5s ease;">
        <title>${label}: ${val} (${Math.round((val / total) * 100)}%)</title>
      </circle>`;
      offset += len;
      return seg;
    }).join("");

    const allLabels = Object.keys(this.VERDICT_COLORS);
    const legend = allLabels.map((label) => {
      const val = breakdown[label] || 0;
      const pct = total ? Math.round((val / total) * 100) : 0;
      return `
        <div class="legend-row">
          <span class="legend-left">
            <span class="legend-dot" style="background:${this.VERDICT_COLORS[label]}"></span>
            <span>${label}</span>
          </span>
          <span class="legend-val">${val} <span class="muted text-xs">(${pct}%)</span></span>
        </div>
      `;
    }).join("");

    return `
      <div class="donut-layout">
        <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-label="Verdict distribution chart">
          <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="rgba(148,163,184,0.12)" stroke-width="${stroke}"/>
          ${segments}
          <text x="50%" y="48%" text-anchor="middle" fill="#f1f5f9" font-size="26" font-weight="800">${total}</text>
          <text x="50%" y="61%" text-anchor="middle" fill="#94a3b8" font-size="10.5" font-weight="700" letter-spacing="0.06em">TOTAL</text>
        </svg>
        <div class="donut-legend">${legend}</div>
      </div>
    `;
  },

  renderActivityBars(timeline = []) {
    const w = 480;
    const h = 175;
    const padX = 28;
    const padTop = 18;
    const padBottom = 34;
    const maxVal = Math.max(3, ...timeline.map((d) => d.count || 0));
    const slotW = (w - padX * 2) / Math.max(1, timeline.length);
    const barW = Math.min(34, slotW * 0.56);

    const gridLines = [0, 0.5, 1].map((f) => {
      const y = padTop + (h - padTop - padBottom) * (1 - f);
      const val = Math.round(maxVal * f);
      return `
        <line x1="${padX}" y1="${y}" x2="${w - padX}" y2="${y}" stroke="rgba(148,163,184,0.12)" stroke-dasharray="3 4"/>
        <text x="${padX - 6}" y="${y + 4}" text-anchor="end" fill="#64748b" font-size="10">${val}</text>
      `;
    }).join("");

    const bars = timeline.map((d, i) => {
      const cx = padX + i * slotW + slotW / 2;
      const chartH = h - padTop - padBottom;
      const barH = d.count > 0 ? Math.max(6, (d.count / maxVal) * chartH) : 3;
      const y = padTop + chartH - barH;
      const flaggedH = d.flagged > 0 ? Math.max(4, (d.flagged / maxVal) * chartH) : 0;
      const fy = padTop + chartH - flaggedH;
      return `
        <g>
          <rect x="${cx - barW / 2}" y="${y}" width="${barW}" height="${barH}" rx="5"
                fill="${d.count > 0 ? 'url(#tlBarGrad)' : 'rgba(148,163,184,0.12)'}">
            <title>${d.label}: ${d.count} total, ${d.flagged} flagged</title>
          </rect>
          ${flaggedH > 0 ? `<rect x="${cx - barW / 2}" y="${fy}" width="${barW}" height="${flaggedH}" rx="5" fill="#f97316" opacity="0.72"/>` : ""}
          ${d.count > 0 ? `<text x="${cx}" y="${y - 5}" text-anchor="middle" fill="#cbd5e1" font-size="10" font-weight="700">${d.count}</text>` : ""}
          <text x="${cx}" y="${h - 12}" text-anchor="middle" fill="#94a3b8" font-size="10.5">${d.label}</text>
        </g>
      `;
    }).join("");

    return `
      <svg viewBox="0 0 ${w} ${h}" width="100%" style="display:block; max-height:190px;" aria-label="7-day verification activity chart">
        <defs>
          <linearGradient id="tlBarGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#8b5cf6"/>
            <stop offset="100%" stop-color="#3b82f6"/>
          </linearGradient>
        </defs>
        ${gridLines}
        ${bars}
      </svg>
    `;
  },

  renderGauge(score = 0, label = "Confidence", color = "#3b82f6") {
    const size = 128;
    const stroke = 11;
    const r = (size - stroke) / 2;
    const c = 2 * Math.PI * r;
    const clamped = Math.max(0, Math.min(100, Number(score) || 0));
    const dash = (clamped / 100) * c;
    return `
      <div style="text-align:center;">
        <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
          <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="rgba(148,163,184,0.16)" stroke-width="${stroke}"/>
          <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="${color}" stroke-width="${stroke}"
                  stroke-linecap="round"
                  stroke-dasharray="${dash.toFixed(1)} ${c.toFixed(1)}"
                  transform="rotate(-90 ${size/2} ${size/2})"
                  style="filter: drop-shadow(0 0 8px ${color}66);"/>
          <text x="50%" y="48%" text-anchor="middle" fill="#f8fafc" font-size="28" font-weight="800">${clamped}%</text>
          <text x="50%" y="63%" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-weight="700" letter-spacing="0.06em">${label.toUpperCase()}</text>
        </svg>
      </div>
    `;
  },
};
