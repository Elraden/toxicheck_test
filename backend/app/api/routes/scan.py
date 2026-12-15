import logging
from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_catalog_session
from app.schemas.scan import (
    BarcodeScanRequest,
    BarcodeScanResponse,
    CompositionScanRequest,
    CompositionScanResponse,
    ScanJobResponse,
)
from app.services.analysis_service import AnalysisService
from app.services.ocr_service import OcrService
from app.services.ocr_catalog import process_ocr_result
from app.services.scan_service import ScanService
from app.services.normalization import outside_composition_codes, split_ingredients_text

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/barcode", response_model=BarcodeScanResponse)
async def scan_barcode(
    payload: BarcodeScanRequest,
    session: AsyncSession = Depends(get_catalog_session),
) -> BarcodeScanResponse:
    service = ScanService(session)

    return await service.scan_barcode(
        barcode=payload.barcode,
        preferences=payload.preferences,
    )


@router.post("/composition", response_model=CompositionScanResponse)
async def scan_composition(
    payload: CompositionScanRequest,
    session: AsyncSession = Depends(get_catalog_session),
) -> CompositionScanResponse:
    ocr = OcrService()
    result = await ocr.recognize_image(
        payload.image_base64,
        source=payload.capture_source,
    )

    analysis = await process_ocr_result(session, result, payload.preferences)
    if analysis is not None:
        logger.info(
            "OCR catalog result source=%s matched=%s unmatched=%r verdict=%s",
            payload.capture_source,
            [{"id": item.ingredient_id, "raw": item.raw_text, "name": item.name,
              "severity": item.severity} for item in analysis.matched],
            analysis.unmatched, analysis.verdict.level,
        )

    return CompositionScanResponse(
        jobId=result.job_id,
        status=result.status,
        captureSource=payload.capture_source,
        message=result.message or "OCR request completed.",
        recognizedText=result.raw_text,
        ingredientsText=result.composition_text,
        allergensText=result.allergens_text,
        confidence=result.confidence,
        processingTimeMs=result.processing_time_ms,
        analysis=analysis,
        requestId=result.request_id, engineVersion=result.engine_version,
        flaggedHazards=result.flagged_hazards, queuedForReview=result.queued_for_review,
        outsideCompositionCodes=outside_composition_codes(result.raw_text or "", result.composition_text or ""),
        reviewQueueStatus=result.review_queue_status,
        tokens=split_ingredients_text(result.composition_text or result.raw_text or ""),
    )


@router.get("/jobs/{job_id}", response_model=ScanJobResponse)
async def get_scan_job(job_id: str) -> ScanJobResponse:
    return ScanJobResponse(
        jobId=job_id,
        status="not_found",
        message="Persistent OCR jobs storage is not connected yet.",
    )
