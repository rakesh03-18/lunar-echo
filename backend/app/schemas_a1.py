"""Validated Pydantic schemas for Advanced A1 Lunar Hazard Detection & Human Review."""
from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class BBoxPxModel(BaseModel):
    x_min: int = Field(ge=0)
    y_min: int = Field(ge=0)
    x_max: int = Field(gt=0)
    y_max: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_positive_box(self) -> "BBoxPxModel":
        if self.x_min >= self.x_max or self.y_min >= self.y_max:
            raise ValueError(f"Invalid bounding box coordinates: [{self.x_min}, {self.y_min}, {self.x_max}, {self.y_max}]")
        return self


class NormalizedBBoxModel(BaseModel):
    x_min: float = Field(ge=0.0, le=1.0)
    y_min: float = Field(ge=0.0, le=1.0)
    x_max: float = Field(gt=0.0, le=1.0)
    y_max: float = Field(gt=0.0, le=1.0)


class A1ImageMetaModel(BaseModel):
    image_id: str
    original_filename: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    format: str
    orientation: Literal["landscape", "portrait", "square"]
    channels: int = Field(ge=1, le=4)
    sha256: str


class A1ModelStatusModel(BaseModel):
    yolo_available: bool
    yolo_model_name: Optional[str] = None
    yolo_model_version: Optional[str] = None
    lunar_trained: bool = False
    gemini_available: bool = False
    segmentation_available: bool = False


class A1InferenceMetaModel(BaseModel):
    mode: Literal["standard", "high_recall"]
    tiling_enabled: bool = True
    tile_size: int = 1024
    tile_overlap: float = 0.25
    multi_scale_enabled: bool = True
    preprocessing: list[str] = Field(default_factory=list)
    processing_time_ms: float = 0.0
    tiles_processed: int = 0


class A1DetectionRecord(BaseModel):
    detection_id: str
    class_id: int
    class_name: str
    label: str
    bbox: BBoxPxModel
    normalized_bbox: NormalizedBBoxModel
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_available: bool = False
    source: Literal["yolo", "gemini_vision", "segmentation", "opencv", "human_review"]
    model_version: Optional[str] = None
    tile_id: Optional[str] = None
    scale: float = 1.0
    verification_status: Literal["unverified", "corroborated", "disputed", "rejected", "human_confirmed"] = "unverified"
    review_required: bool = False
    segmentation_mask: Optional[list[list[float]]] = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class A1DetectionSummaryModel(BaseModel):
    total_detections: int = 0
    by_class: dict[str, int] = Field(default_factory=dict)
    by_source: dict[str, int] = Field(default_factory=dict)
    high_confidence_count: int = 0
    uncertain_count: int = 0
    duplicate_count_removed: int = 0
    tiles_processed: int = 0
    processing_time_ms: float = 0.0


class A1DetectionReviewRequest(BaseModel):
    analysis_id: str = Field(min_length=1, max_length=128)
    review_status: Literal["human_confirmed", "rejected", "disputed"] = "human_confirmed"
    reviewer_label: Optional[str] = Field(default=None, max_length=64)
    reviewer: str = Field(default="OPERATOR", min_length=1, max_length=64)
    notes: str = Field(default="", max_length=600)


class A1DetectionCorrectRequest(BaseModel):
    analysis_id: str = Field(min_length=1, max_length=128)
    bbox: BBoxPxModel
    reviewer_label: Optional[str] = Field(default=None, max_length=64)
    reviewer: str = Field(default="OPERATOR", min_length=1, max_length=64)
    notes: str = Field(default="", max_length=600)


class A1MissedHazardRequest(BaseModel):
    class_name: str = Field(min_length=1, max_length=64)
    bbox: BBoxPxModel
    reviewer: str = Field(default="OPERATOR", min_length=1, max_length=64)
    notes: str = Field(default="", max_length=600)
