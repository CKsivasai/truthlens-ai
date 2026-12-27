"""Single-command launcher for TruthLens AI."""
from __future__ import annotations

import os
import uvicorn


if __name__ == "__main__":
    port = int(os.getenv("TRUTHLENS_PORT") or os.getenv("PORT") or "8080")
    host = os.getenv("TRUTHLENS_HOST") or ("0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    print(f"\n  TruthLens AI running at: http://{host}:{port}\n")
    uvicorn.run("app.main:app", host=host, port=port, reload=False)
