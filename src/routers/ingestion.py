"""CSV/statement upload, cleaning, categorization, and persistence (the /clean endpoint)."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from db import get_categories, get_connection, save_transactions_from_df
from ..amount_utils import normalize_amount_series
from ..api_shared import OUTPUT_DIR, _safe_value
from ..category_assigner import assign_category_smart
from ..ingestion import MappingRequiredError, load_and_normalize
from ..merchant_cleaner import clean_merchant, is_readable
from ..output_paths import build_versioned_output_names
from ..report import generate_report
from ..schemas import CategoryBreakdown, CleanResponse, CleanedRowSample

router = APIRouter()


@router.post("/clean", response_model=CleanResponse)
async def clean_statements(
    files: List[UploadFile] = File(...),
    mappings: Optional[str] = Form(None),
) -> CleanResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    temp_dir = Path(tempfile.mkdtemp(prefix="bank_cleaner_api_"))
    csv_paths: List[str] = []
    try:
        for upload in files:
            filename = upload.filename or f"upload_{len(csv_paths) + 1}.csv"
            destination = temp_dir / filename
            with destination.open("wb") as fh:
                while chunk := await upload.read(8192):
                    fh.write(chunk)
            await upload.close()
            csv_paths.append(str(destination))

        mapping_overrides: Optional[Dict[str, Dict[str, str]]] = None
        if mappings:
            try:
                parsed_mappings = json.loads(mappings)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=400, detail="Invalid mappings JSON") from exc
            if not isinstance(parsed_mappings, dict):
                raise HTTPException(status_code=400, detail="mappings must be an object")
            mapping_overrides = {
                str(signature): {
                    str(field): str(column) if column is not None else ""
                    for field, column in overrides.items()
                }
                for signature, overrides in parsed_mappings.items()
                if isinstance(overrides, dict)
            }

        try:
            df = load_and_normalize(
                csv_paths,
                mapping_overrides=mapping_overrides,
                require_mapping_setup=True,
            )
        except MappingRequiredError as exc:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "column_mapping_required",
                    "message": "Completa il setup colonne per importare questi estratti conto.",
                    "setups": exc.setups,
                },
            ) from exc
        if df.empty:
            raise HTTPException(status_code=400, detail="No transactions found")

        if "merchant_clean" not in df.columns:
            df["merchant_clean"] = df["merchant_raw"].apply(clean_merchant)
        else:
            df["merchant_clean"] = df["merchant_clean"].fillna("").astype(str)

        conn = get_connection()
        try:
            df["category_id"] = df.apply(
                lambda row: assign_category_smart(
                    conn,
                    merchant_clean=row.get("merchant_clean"),
                    merchant_raw=row.get("merchant_raw"),
                    amount=row.get("amount"),
                    description=row.get("description"),
                ),
                axis=1,
            )
        finally:
            conn.close()

        categories_snapshot = get_categories()
        df["category"] = df["category_id"].apply(
            lambda cat_id: categories_snapshot.get(cat_id, categories_snapshot["unknown"])
        )

        total_transactions = len(df)
        readable_merchants = int(df["merchant_clean"].apply(is_readable).sum())
        readable_ratio = readable_merchants / total_transactions if total_transactions else 0.0

        amounts = normalize_amount_series(df.get("amount", pd.Series(dtype=float)))
        df["amount_numeric"] = amounts.fillna(0.0)
        category_summary_df = (
            df.groupby("category")["amount_numeric"].agg(count="size", amount_sum="sum").reset_index()
        )
        category_summary = [
            CategoryBreakdown(
                category=str(row["category"]),
                count=int(row["count"]),
                amount_sum=float(row["amount_sum"]),
            )
            for _, row in category_summary_df.iterrows()
        ]

        sample_columns = [
            col
            for col in ["date", "merchant_raw", "merchant_clean", "amount", "category", "source_file"]
            if col in df.columns
        ]
        sample_rows = df[sample_columns].head(20) if sample_columns else pd.DataFrame()
        sample: List[CleanedRowSample] = []
        if not sample_rows.empty:
            coerced_sample_amounts = (
                normalize_amount_series(sample_rows["amount"])
                if "amount" in sample_rows.columns
                else None
            )
            for idx, row in sample_rows.iterrows():
                amount_value = None
                if coerced_sample_amounts is not None:
                    amount_raw = coerced_sample_amounts.iloc[idx]
                    if pd.notna(amount_raw):
                        amount_value = float(round(amount_raw, 2))

                sample.append(
                    CleanedRowSample(
                        date=_safe_value(row.get("date")),
                        merchant_raw=_safe_value(row.get("merchant_raw")),
                        merchant_clean=_safe_value(row.get("merchant_clean")),
                        amount=amount_value,
                        category=_safe_value(row.get("category")),
                        source_file=_safe_value(row.get("source_file")),
                    )
                )

        output_df = df.drop(columns=["amount_numeric"], errors="ignore")
        csv_url: Optional[str] = None
        report_url: Optional[str] = None
        output_names = build_versioned_output_names()
        try:
            merged_csv_path = OUTPUT_DIR / output_names.csv_name
            output_df.to_csv(merged_csv_path, index=False)
            csv_url = f"/output/{merged_csv_path.name}"
        except Exception as exc:
            print(f"Warning: CSV export failed: {exc}")

        try:
            report_path = OUTPUT_DIR / output_names.report_name
            generate_report(output_df, str(report_path))
            report_url = f"/output/{report_path.name}"
        except Exception as exc:
            print(f"Warning: Report generation failed: {exc}")

        inserted = skipped = 0
        try:
            inserted, skipped = save_transactions_from_df(output_df)
        except Exception as exc:
            # Log to console, but don't block the API response
            print(f"Warning: DB persistence failed: {exc}")

        response = CleanResponse(
            total_transactions=total_transactions,
            readable_merchants=readable_merchants,
            readable_ratio=readable_ratio,
            category_summary=category_summary,
            sample=sample,
            report_url=report_url,
            csv_url=csv_url,
            inserted=inserted,
            skipped=skipped,
        )
        return response
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

