from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class Payload(BaseModel):
    model_config = ConfigDict(extra='forbid')


class StudyInput(Payload):
    title: str = Field(min_length=1, max_length=200)
    instruction: str = Field(min_length=1, max_length=10000)
    scenario: Literal['comparison', 'ocr_quality']
    protocol_version: str = Field(default='2', min_length=1, max_length=40)


class StudyEdit(Payload):
    title: str = Field(min_length=1, max_length=200)
    instruction: str = Field(min_length=1, max_length=10000)
    protocol_version: str = Field(min_length=1, max_length=40)


class StudyState(Payload):
    is_open: bool


class RunInput(Payload):
    id: UUID
    study_id: UUID
    assignment_id: UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    exclusion_codes: list[str] = Field(default_factory=list, max_length=100)
    consent: Literal[True]


class StageInput(Payload):
    revision: int = Field(ge=0)
    action: Literal['start_manual', 'save_manual', 'finish_manual', 'save_external_search', 'start_app', 'save_app', 'finish_app', 'annotate', 'abort', 'start_barcode', 'finish_barcode', 'skip_manual', 'skip_app', 'skip_barcode']
    answers: dict[str, Literal['present', 'absent', 'unknown']] = Field(default_factory=dict, max_length=2000)
    external_search_used: bool | None = None
    selected_attempt_id: UUID | None = None
    selected_barcode_attempt_id: UUID | None = None
    user_label_text: str = Field(default='', max_length=30000)
    skip_label: bool = False
    reason: str = Field(default='', max_length=1000)


RESEARCH_PHOTO_MAX_BYTES = 32 * 1024 * 1024
RESEARCH_OCR_MAX_BYTES = 12 * 1024 * 1024


class PhotoInput(Payload):
    id: UUID
    image_base64: str = Field(min_length=1, max_length=4 * ((RESEARCH_PHOTO_MAX_BYTES + 2) // 3) + 128)


class AttemptInput(Payload):
    id: UUID
    photo_id: UUID
    capture_source: Literal['browser_camera', 'native_camera', 'file'] = 'file'
    # New clients send exactly the same Canvas-prepared JPEG as the ordinary scanner.
    # Older clients remain compatible with server-side preparation.
    prepared_image_base64: str | None = Field(default=None, min_length=1, max_length=4 * ((RESEARCH_OCR_MAX_BYTES + 2) // 3) + 128)
    rotation_quarter_turns: int = Field(default=0, ge=0, le=3)


class DisplayInput(Payload):
    app_e2e_ms: int = Field(ge=0, le=3600000)


class ValidationInput(Payload):
    revision: int = Field(ge=0)
    status: Literal['unreviewed', 'confirmed', 'clarification', 'unverifiable'] | None = None
    personal_e_answers: dict[str, Literal['present', 'absent', 'unknown']] | None = Field(default=None, max_length=100)
    verified_label_text: str = Field(default='', max_length=30000)
    ground_truth_e_codes: list[str] = Field(default_factory=list, max_length=2000)
    full_ground_truth_e_codes: list[str] | None = Field(default=None, max_length=2000)
    comment: str = Field(default='', max_length=10000)


class LinkCaseInput(Payload):
    case_id: UUID
