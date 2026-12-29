from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class ShipmentCreate(BaseModel):
    origin: str = Field(..., min_length=2, description="Origin port name")
    destination: str = Field(..., min_length=2, description="Destination port name")
    origin_country: Optional[str] = None
    cargo_type: str = Field(default="General Merchandise")
    container_type: str = Field(default="20FT Standard")
    container_quantity: int = Field(default=1, ge=1, le=500)
    cargo_weight: float = Field(default=1000.0, gt=0)
    departure_date: Optional[str] = None
    priority: str = Field(default="BALANCED")
    special_instructions: Optional[str] = None
    cargo_description: Optional[str] = None
    country_of_origin: Optional[str] = None
    destination_country: Optional[str] = None
    declared_hs_code: Optional[str] = None

    @field_validator("origin", "destination")
    @classmethod
    def normalize_port_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Port name must contain at least two characters.")
        if len(cleaned) > 128:
            raise ValueError("Port name cannot exceed 128 characters.")
        return cleaned

    @field_validator("origin_country", "destination_country", "country_of_origin")
    @classmethod
    def normalize_country_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) > 128:
            raise ValueError("Country name cannot exceed 128 characters.")
        return cleaned


class ShipmentUpdate(BaseModel):
    status: Optional[str] = None
    special_instructions: Optional[str] = None
    cargo_description: Optional[str] = None
    country_of_origin: Optional[str] = None
    destination_country: Optional[str] = None
    declared_hs_code: Optional[str] = None


class ShipmentResponse(BaseModel):
    id: str
    customer_id: str
    origin: str
    destination: str
    origin_country: Optional[str] = None
    cargo_type: str
    container_type: str
    container_quantity: int
    cargo_weight: float
    departure_date: Optional[str] = None
    priority: str
    special_instructions: Optional[str] = None
    cargo_description: Optional[str] = None
    country_of_origin: Optional[str] = None
    destination_country: Optional[str] = None
    declared_hs_code: Optional[str] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
