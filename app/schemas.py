"""Pydantic schemas for request/response models."""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import date


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    address: str = Field(..., min_length=1, max_length=200)
    phone: Optional[str] = Field(None, max_length=20)
    tank_capacity_liters: float = Field(default=90.0, gt=0, le=1000)


class CustomerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    address: Optional[str] = Field(None, min_length=1, max_length=200)
    phone: Optional[str] = Field(None, max_length=20)
    tank_capacity_liters: Optional[float] = Field(None, gt=0, le=1000)


class CustomerResponse(BaseModel):
    id: int
    name: str
    address: str
    phone: Optional[str]
    tank_capacity_liters: float
    created_at: str
    updated_at: str


class DeliveryCreate(BaseModel):
    customer_id: int
    delivery_date: date
    quantity_liters: float = Field(..., gt=0, le=1000)
    notes: Optional[str] = None


class DeliveryResponse(BaseModel):
    id: int
    customer_id: int
    delivery_date: str
    quantity_liters: float
    notes: Optional[str]
    created_at: str


class CustomerStatus(BaseModel):
    customer_id: int
    customer_name: str
    last_delivery_date: Optional[str]
    last_delivery_liters: Optional[float]
    estimated_remaining_liters: Optional[float]
    estimated_empty_date: Optional[str]
    days_until_empty: Optional[int]
    daily_consumption_rate: Optional[float]
    alert_level: str  # "ok", "warning", "critical"


class AlertResponse(BaseModel):
    id: int
    customer_id: int
    customer_name: str
    alert_type: str
    message: str
    estimated_empty_date: Optional[str]
    is_read: bool
    created_at: str


class TemperatureData(BaseModel):
    date: str
    avg_temp: float
    min_temp: float
    max_temp: float
