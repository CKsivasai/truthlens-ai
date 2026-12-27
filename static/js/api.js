/* TruthLens AI API Client */
const API = {
  async request(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const isJson = (res.headers.get("content-type") || "").includes("application/json");
    const data = isJson ? await res.json() : await res.text();
    if (!res.ok) {
      const msg = (data && data.detail) || (typeof data === "string" && data) || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return data;
  },

  health() {
    return this.request("/api/health");
  },

  dashboard() {
    return this.request("/api/dashboard");
  },

  listInvestigations({ search = "", verdict = "All", input_type = "all" } = {}) {
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (verdict && verdict !== "All") params.set("verdict", verdict);
    if (input_type && input_type !== "all") params.set("input_type", input_type);
    return this.request(`/api/investigations?${params.toString()}`);
  },

  getInvestigation(id) {
    return this.request(`/api/investigations/${encodeURIComponent(id)}`);
  },

  deleteInvestigation(id) {
    return this.request(`/api/investigations/${encodeURIComponent(id)}`, { method: "DELETE" });
  },

  verifyText(payload) {
    return this.request("/api/verify/text", { method: "POST", body: JSON.stringify(payload) });
  },

  extractUrl(url) {
    return this.request("/api/url/extract", { method: "POST", body: JSON.stringify({ url }) });
  },

  verifyUrl(url) {
    return this.request("/api/verify/url", { method: "POST", body: JSON.stringify({ url }) });
  },

  uploadImage(payload) {
    return this.request("/api/upload-image", { method: "POST", body: JSON.stringify(payload) });
  },

  verifyScreenshot(payload) {
    return this.request("/api/verify/screenshot", { method: "POST", body: JSON.stringify(payload) });
  },

  sourcesGuide() {
    return this.request("/api/sources/guide");
  },

  pdfUrl(id) {
    return `/api/investigations/${encodeURIComponent(id)}/pdf`;
  },
};
