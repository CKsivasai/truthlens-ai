/* Free client-side OCR via Tesseract.js (CDN lazy-loaded) with graceful offline fallback */
const OCR = {
  _scriptPromise: null,

  loadTesseract() {
    if (window.Tesseract) return Promise.resolve(window.Tesseract);
    if (this._scriptPromise) return this._scriptPromise;
    this._scriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js";
      s.async = true;
      s.onload = () => (window.Tesseract ? resolve(window.Tesseract) : reject(new Error("OCR library did not initialize.")));
      s.onerror = () => {
        this._scriptPromise = null;
        reject(new Error("Could not load free Tesseract.js OCR library (offline or CDN blocked)."));
      };
      document.head.appendChild(s);
    });
    return this._scriptPromise;
  },

  async extractText(imageSource, onProgress) {
    const Tesseract = await this.loadTesseract();
    const result = await Tesseract.recognize(imageSource, "eng", {
      logger: (m) => {
        if (onProgress && m.status) {
          onProgress(m.status, Math.round((m.progress || 0) * 100));
        }
      },
    });
    return {
      text: ((result && result.data && result.data.text) || "").trim(),
      confidence: result && result.data && typeof result.data.confidence === "number"
        ? Math.round(result.data.confidence * 10) / 10
        : null,
      engine: "browser-tesseract-js",
    };
  },
};
