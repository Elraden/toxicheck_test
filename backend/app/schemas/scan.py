from pydantic import BaseModel, ConfigDict, Field

from app.schemas.ocr import HazardFlag
from app.schemas.analysis import AnalyzeIngredientsResponse, AnalysisPreferences


class BarcodeScanRequest(BaseModel):
    barcode: str = Field(min_length=4, max_length=32)
    preferences: AnalysisPreferences = Field(default_factory=AnalysisPreferences)


class BarcodeScanResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    barcode: str
    product_found: bool = Field(alias="productFound")
    product_name: str | None = Field(default=None, alias="productName")
    brand: str | None = None
    ingredients_text: str | None = Field(default=None, alias="ingredientsText")
    analysis: AnalyzeIngredientsResponse | None = None
    message: str | None = None


class CompositionScanRequest(BaseModel):
    image_base64: str = Field(alias="imageBase64", min_length=1, max_length=16 * 1024 * 1024 + 128)
    capture_source: str = Field(default="unknown", alias="captureSource")
    preferences: AnalysisPreferences = Field(default_factory=AnalysisPreferences)


class CompositionScanResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    job_id: str | None = Field(default=None, alias="jobId")
    status: str
    capture_source: str | None = Field(default=None, alias="captureSource")
    message: str
    recognized_text: str | None = Field(default=None, alias="recognizedText")
    ingredients_text: str | None = Field(default=None, alias="ingredientsText")
    allergens_text: str | None = Field(default=None, alias="allergensText")
    confidence: float | None = None
    processing_time_ms: int | None = Field(default=None, alias="processingTimeMs")
    analysis: AnalyzeIngredientsResponse | None = None
    request_id: str | None = Field(default=None, alias="requestId")
    tokens: list[str] = Field(default_factory=list)
    flagged_hazards: list[HazardFlag] = Field(default_factory=list, alias="flaggedHazards")
    outside_composition_codes: list[str] = Field(default_factory=list, alias="outsideCompositionCodes")
    queued_for_review: int = Field(default=0, alias="queuedForReview")
    review_queue_status: str = Field(default="available", alias="reviewQueueStatus")
    engine_version: str | None = Field(default=None, alias="engineVersion")



class ScanJobResponse(BaseModel):
    job_id: str = Field(alias="jobId")
    status: str
    recognized_text: str | None = Field(default=None, alias="recognizedText")
    analysis: AnalyzeIngredientsResponse | None = None
    message: str | None = None
