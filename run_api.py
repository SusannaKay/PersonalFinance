"""Helper script to launch the FastAPI server safely for local use."""

from __future__ import annotations

import os

import uvicorn

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8001


if __name__ == "__main__":
    host = os.getenv("PERSONAL_FINANCE_HOST", DEFAULT_HOST)
    port = int(os.getenv("PERSONAL_FINANCE_PORT", str(DEFAULT_PORT)))
    if host not in {"127.0.0.1", "localhost"}:
        print(
            "WARNING: PersonalFinance contains private financial data. "
            "Only expose it outside localhost behind authentication."
        )
    uvicorn.run("src.api:app", host=host, port=port, reload=True)
