from __future__ import annotations

import io
import os
import hashlib
import sys
import uuid
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))

from rule_extractor import extract_policy  # noqa: E402
from normalizer import normalize_policy  # noqa: E402
from chat_assistant import (  # noqa: E402
    GROQ_MODEL,
    ask_hosted_model,
    build_comparison_context,
    is_hosted_model_configured,
)

app = FastAPI(title="PolicyCompare AI API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Demo-friendly in-memory document store. Uploaded PDFs are not written to disk.
DOCUMENTS: dict[str, dict[str, Any]] = {}
DOCUMENT_HASHES: dict[str, str] = {}


class CompareRequest(BaseModel):
    document_ids: list[str] = Field(min_length=2)


class ChatRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1)
    question: str = Field(min_length=1, max_length=4000)
    history: list[dict[str, str]] = Field(default_factory=list)
    consent: bool = False


def _get_documents(ids: list[str]) -> list[dict[str, Any]]:
    missing = [item for item in ids if item not in DOCUMENTS]
    if missing:
        raise HTTPException(404, "One or more uploaded documents are no longer available. Please upload them again.")
    return [DOCUMENTS[item]["policy"] for item in ids]


def _json_safe_policy(policy: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in policy.items() if k != "pdf_bytes"}


@app.get("/api/health")
def health():
    return {"status": "ok", "model": GROQ_MODEL, "ai_configured": is_hosted_model_configured()}


@app.post("/api/upload")
async def upload_pdfs(files: list[UploadFile] = File(...)):
    results = []
    for uploaded in files:
        if not uploaded.filename or not uploaded.filename.lower().endswith(".pdf"):
            results.append({"filename": uploaded.filename or "unknown", "error": "Only PDF files are supported."})
            continue
        raw = await uploaded.read()
        if not raw:
            results.append({"filename": uploaded.filename, "error": "The file is empty."})
            continue

        # Prevent identical PDFs from appearing multiple times in the workspace.
        digest = hashlib.sha256(raw).hexdigest()
        existing_id = DOCUMENT_HASHES.get(digest)
        if existing_id and existing_id in DOCUMENTS:
            existing = DOCUMENTS[existing_id]
            results.append({
                "id": existing_id,
                "filename": existing["policy"].get("source_document", uploaded.filename),
                "policy": _json_safe_policy(existing["policy"]),
                "duplicate": True,
                "message": "This exact PDF is already uploaded; the existing document was reused."
            })
            continue

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp:
                temp.write(raw)
                temp_path = Path(temp.name)
            policy = extract_policy(temp_path)
            policy["source_document"] = uploaded.filename
            policy = normalize_policy(policy)
            doc_id = str(uuid.uuid4())
            DOCUMENTS[doc_id] = {"policy": policy, "pdf": raw, "sha256": digest}
            DOCUMENT_HASHES[digest] = doc_id
            results.append({"id": doc_id, "filename": uploaded.filename, "policy": _json_safe_policy(policy), "duplicate": False})
        except Exception as exc:
            results.append({"filename": uploaded.filename, "error": str(exc)})
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()
    return {"documents": results}


@app.get("/api/documents")
def list_documents():
    return {
        "documents": [
            {
                "id": doc_id,
                "filename": item["policy"].get("source_document", "policy.pdf"),
                "policy": _json_safe_policy(item["policy"]),
            }
            for doc_id, item in DOCUMENTS.items()
        ]
    }


@app.get("/api/documents/{document_id}/file")
def document_file(document_id: str):
    item = DOCUMENTS.get(document_id)
    if not item:
        raise HTTPException(404, "Document not found")
    filename = item["policy"].get("source_document", "policy.pdf")
    return StreamingResponse(io.BytesIO(item["pdf"]), media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{filename}"'})


@app.post("/api/compare")
def compare(request: CompareRequest):
    policies = _get_documents(request.document_ids)
    premium_rows = []
    for policy in policies:
        premium_rows.append({
            "insurer_name": policy.get("insurer_name") or "Unknown insurer",
            "base_premium": policy.get("base_premium"),
            "declared_total": policy.get("declared_total"),
            "calculated_total": policy.get("calculated_total"),
            "review_required": policy.get("review_required", True),
            "review_reasons": policy.get("review_reasons", []),
            "source_document": policy.get("source_document"),
        })
    valid = [r for r in premium_rows if isinstance(r["declared_total"], (int, float)) and not r["review_required"]]
    lowest = min(valid, key=lambda x: x["declared_total"]) if valid else None
    for row in premium_rows:
        if lowest and isinstance(row["declared_total"], (int, float)):
            row["difference_from_lowest"] = round(row["declared_total"] - lowest["declared_total"], 2)
            row["percentage_above_lowest"] = round(row["difference_from_lowest"] / lowest["declared_total"] * 100, 2) if lowest["declared_total"] else None
        else:
            row["difference_from_lowest"] = None
            row["percentage_above_lowest"] = None

    coverage_names = []
    for p in policies:
        for c in p.get("coverages", []):
            name = c.get("normalized_name") or c.get("coverage_name") or "Unmapped coverage"
            if name not in coverage_names:
                coverage_names.append(name)
    coverage_rows = []
    for name in coverage_names:
        cells = []
        for p in policies:
            found = next((c for c in p.get("coverages", []) if (c.get("normalized_name") or c.get("coverage_name")) == name), None)
            cells.append({"insurer": p.get("insurer_name") or "Unknown insurer", "limit": found.get("limit") if found else None, "deductible": found.get("deductible") if found else None, "premium": found.get("base_premium") if found else None, "source_document": p.get("source_document"), "source_page": found.get("source_page") if found else None})
        coverage_rows.append({"coverage": name, "cells": cells})

    adjustments = []
    for p in policies:
        totals = {"discount": 0.0, "surcharge": 0.0, "endorsement": 0.0, "fee": 0.0}
        details = []
        for a in p.get("premium_adjustments", []):
            kind, amount = a.get("adjustment_type", "unknown"), a.get("amount")
            if kind in totals and isinstance(amount, (int, float)):
                totals[kind] += amount
            details.append({"name": a.get("adjustment_name"), "type": kind, "amount": amount, "source_page": a.get("source_page")})
        net = -totals["discount"] + totals["surcharge"] + totals["endorsement"] + totals["fee"]
        adjustments.append({"insurer": p.get("insurer_name") or "Unknown insurer", **totals, "net_adjustment": round(net, 2), "details": details})

    return {
        "policy_count": len(policies),
        "insurers": [p.get("insurer_name") or "Unknown insurer" for p in policies],
        "premium_comparison": premium_rows,
        "lowest_premium_insurer": lowest["insurer_name"] if lowest else None,
        "lowest_premium": lowest["declared_total"] if lowest else None,
        "coverage_rows": coverage_rows,
        "adjustments": adjustments,
        "validated_count": len(valid),
        "review_count": sum(bool(p.get("review_required")) for p in policies),
        "disclaimer": "Comparison is based on extracted declaration information. It does not establish identical underwriting assumptions, policy exclusions, or overall insurance suitability."
    }


@app.post("/api/chat")
def chat(request: ChatRequest):
    if not request.consent:
        raise HTTPException(403, "Please provide consent before sending policy information to GroqCloud.")
    if not is_hosted_model_configured():
        raise HTTPException(503, "Groq is not configured. Add GROQ_API_KEY to your backend .env file and restart the server.")
    policies = _get_documents(request.document_ids)
    context = build_comparison_context(policies)
    try:
        answer = ask_hosted_model(request.question, context, history=request.history)
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"answer": answer, "model": GROQ_MODEL}


# Keep the frontend mount last so /api routes are matched first.
app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
