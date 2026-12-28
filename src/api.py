"""FastAPI application assembly: bootstraps the database, configures CORS and
the static /output mount, and wires together the domain routers.

The actual endpoint implementations live in src/routers/ (one module per
domain), request/response models in src/schemas.py, and cross-router helpers
in src/api_shared.py — this file only assembles them.
"""

from __future__ import annotations

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

load_dotenv()

from db import bootstrap_db  # noqa: E402

from .api_shared import OUTPUT_DIR  # noqa: E402
from .routers import analysis, behavior, core, ingestion, planning, summary, transactions  # noqa: E402

bootstrap_db()

app = FastAPI(title="bank-cleaner API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")

app.include_router(core.router)
app.include_router(summary.router)
app.include_router(behavior.router)
app.include_router(analysis.router)
app.include_router(planning.router)
app.include_router(transactions.router)
app.include_router(ingestion.router)
