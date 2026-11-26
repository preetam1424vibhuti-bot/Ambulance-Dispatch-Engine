"""
Domain models for PS-066 Ambulance Dispatch and Priority Queueing Engine.
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional, List, Set


class AmbulanceType(str, Enum):
    ALS = "ALS"
    BLS = "BLS"
    NEONATAL = "NEONATAL"


class AmbulanceStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    DISPATCHED = "DISPATCHED"
    EN_ROUTE = "EN_ROUTE"
    ON_SCENE = "ON_SCENE"
    TRANSPORTING = "TRANSPORTING"
    AT_HOSPITAL = "AT_HOSPITAL"
    HANDOVER = "HANDOVER"


class Priority(int, Enum):
    P1 = 1
    P2 = 2
    P3 = 3
    P4 = 4

    def __str__(self) -> str:
        return f"P{self.value}"


class ComplaintCategory(str, Enum):
    CARDIAC_ARREST = "CARDIAC_ARREST"
    UNRESPONSIVE = "UNRESPONSIVE"
    MAJOR_TRAUMA = "MAJOR_TRAUMA"
    BREATHING_DIFFICULTY = "BREATHING_DIFFICULTY"
    CHEST_PAIN = "CHEST_PAIN"
    STROKE_SYMPTOMS = "STROKE_SYMPTOMS"
    SEVERE_BLEEDING = "SEVERE_BLEEDING"
    OBSTETRIC_EMERGENCY = "OBSTETRIC_EMERGENCY"
    NEONATAL_DISTRESS = "NEONATAL_DISTRESS"
    FRACTURE = "FRACTURE"
    MODERATE_PAIN = "MODERATE_PAIN"
    FEVER_WITH_RISK = "FEVER_WITH_RISK"
    MINOR_INJURY = "MINOR_INJURY"
    FEVER = "FEVER"
    OTHER = "OTHER"


class HospitalSpecialty(str, Enum):
    CARDIAC = "CARDIAC"
    STROKE = "STROKE"
    TRAUMA = "TRAUMA"
    OBSTETRIC = "OBSTETRIC"
    NEONATAL = "NEONATAL"
    GENERAL = "GENERAL"


@dataclass(frozen=True)
class Ambulance:
    ambulance_id: str
    ambulance_type: AmbulanceType
    station_id: str
    base_lat: Decimal
    base_lon: Decimal
    fuel_range_km: Decimal
    registration_no: str


@dataclass(frozen=True)
class Hospital:
    hospital_id: str
    hospital_name: str
    latitude: Decimal
    longitude: Decimal
    specialties: Set[str]
    on_diversion: bool = False


@dataclass(frozen=True)
class HospitalBed:
    hospital_id: str
    specialty: str
    beds_available: int


@dataclass(frozen=True)
class Crew:
    crew_id: str
    crew_lead: str
    paramedic: str
    driver: str


@dataclass(frozen=True)
class CrewShift:
    crew_id: str
    ambulance_id: str
    shift_start_ts: datetime
    shift_end_ts: datetime


@dataclass(frozen=True)
class Call:
    call_id: str
    call_ts: datetime
    latitude: Decimal
    longitude: Decimal
    complaint_category: ComplaintCategory
    symptom_flags: Set[str]
    caller_reported_age: Optional[int]
    patients: int
    bpl: bool
    government_referred: bool
