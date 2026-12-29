"""Assembles the FastAPI app: database, CORS for the dev server, exported files, routers."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from db import bootstrap_db

from .api_shared import OUTPUT_DIR
from .routers import analysis, core, ingestion, planning, summary, transactions

bootstrap_db()

app = FastAPI(title="Personal Finance API", version="1.0")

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
app.include_router(analysis.router)
app.include_router(planning.router)
app.include_router(transactions.router)
app.include_router(ingestion.router)
