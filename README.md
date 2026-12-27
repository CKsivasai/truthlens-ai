# TruthLens AI — Smart Fake News & Misinformation Detector

An evidence-first, free, keyless misinformation detection web application built with **FastAPI**, **SQLite**, **pure-Python PDF generation**, **Tesseract.js OCR**, and a responsive dark-theme **HTML/CSS/JS** dashboard.

## Run Locally

From `c:\Users\ckg18\Desktop\anu`:

```powershell
cd truthlens_ai
..\.venv\Scripts\python.exe run.py
```

Then open **http://127.0.0.1:8080** in your browser.

No paid API keys, no Node.js build step, and no extra pip installs are required.

## Run Automated Tests

```powershell
..\.venv\Scripts\python.exe truthlens_ai\tests\test_truthlens.py
```

## Optional Free Enhancements

- **Local OCR (offline screenshot text extraction):** Install Tesseract OCR on Windows (`tesseract` in `PATH`) — TruthLens AI automatically uses it on upload, otherwise falls back to free browser-side **Tesseract.js** OCR plus editable text entry.
- **Optional Local LLM Explanation (Ollama):** Set `OLLAMA_MODEL` (e.g. `llama3.2`) if Ollama is running at `http://localhost:11434` to append a local model synthesis clearly separated from retrieved factual evidence.
