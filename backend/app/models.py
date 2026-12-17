"""Request and response shapes. These match docs/CONTRACTS.md: change both together."""
from typing import Literal, Optional
from pydantic import BaseModel

PatientType = Literal["trauma", "cardiac", "other"]
TripStatus = Literal["pending", "active", "completed", "cancelled"]
SignalState = Literal["normal", "clearing", "released"]


class Point(BaseModel):
    lat: float
    lng: float


class TripCreate(BaseModel):
    ambulance_id: str
    patient_type: PatientType = "other"
    origin: Point
    destination: Optional[Point] = None  # None = nearest suitable hospital
    auto_start: bool = False             # critical cases can skip approval


class LocationUpdate(BaseModel):
    lat: float
    lng: float
    speed_mps: Optional[float] = None
    ts: Optional[float] = None


class JunctionOut(BaseModel):
    id: str
    name: str
    lat: float
    lng: float
    state: SignalState


class TripOut(BaseModel):
    trip_id: str
    ambulance_id: str
    patient_type: PatientType
    status: TripStatus
    hospital_id: Optional[str]
    route: list[Point]
    junction_ids: list[str]
    eta_s: Optional[float] = None
    position: Optional[Point] = None
