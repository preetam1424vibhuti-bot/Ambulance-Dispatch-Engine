"""
CSV Input loaders and validation for PS-066.
Parses initial domain data files with strict validation:
- ambulances.csv
- hospitals.csv
- hospital_beds.csv
- crews.csv
- crew_shifts.csv
- calls.csv
"""
import csv
import os
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Set

from .models import (
    Ambulance,
    AmbulanceType,
    Hospital,
    HospitalBed,
    Crew,
    CrewShift,
    Call,
    ComplaintCategory,
)

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_timestamp(ts_str: str) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM:SS' string into datetime."""
    return datetime.strptime(ts_str.strip(), DATETIME_FORMAT)


def parse_bool(bool_str: str) -> bool:
    """Parse 'true'/'false' case-insensitively."""
    val = bool_str.strip().lower()
    if val == "true":
        return True
    if val == "false":
        return False
    raise ValueError(f"Invalid boolean value: '{bool_str}'")


def load_ambulances(filepath: str) -> Dict[str, Ambulance]:
    ambulances: Dict[str, Ambulance] = {}
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            amb = Ambulance(
                ambulance_id=row["ambulance_id"].strip(),
                ambulance_type=AmbulanceType(row["ambulance_type"].strip()),
                station_id=row["station_id"].strip(),
                base_lat=Decimal(row["base_lat"].strip()),
                base_lon=Decimal(row["base_lon"].strip()),
                fuel_range_km=Decimal(row["fuel_range_km"].strip()),
                registration_no=row["registration_no"].strip(),
            )
            ambulances[amb.ambulance_id] = amb
    return ambulances


def load_hospitals(filepath: str) -> Dict[str, Hospital]:
    hospitals: Dict[str, Hospital] = {}
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            specialties = {s.strip() for s in row["specialties"].split(";") if s.strip()}
            hosp = Hospital(
                hospital_id=row["hospital_id"].strip(),
                hospital_name=row["hospital_name"].strip(),
                latitude=Decimal(row["latitude"].strip()),
                longitude=Decimal(row["longitude"].strip()),
                specialties=specialties,
                on_diversion=parse_bool(row["on_diversion"]),
            )
            hospitals[hosp.hospital_id] = hosp
    return hospitals


def load_hospital_beds(filepath: str) -> Dict[Tuple[str, str], int]:
    """
    Returns map: (hospital_id, specialty) -> beds_available (int).
    """
    beds: Dict[Tuple[str, str], int] = {}
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            hid = row["hospital_id"].strip()
            spec = row["specialty"].strip()
            count = int(row["beds_available"].strip())
            beds[(hid, spec)] = count
    return beds


def load_crews(filepath: str) -> Dict[str, Crew]:
    crews: Dict[str, Crew] = {}
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            crew = Crew(
                crew_id=row["crew_id"].strip(),
                crew_lead=row["crew_lead"].strip(),
                paramedic=row["paramedic"].strip(),
                driver=row["driver"].strip(),
            )
            crews[crew.crew_id] = crew
    return crews


def load_crew_shifts(filepath: str) -> List[CrewShift]:
    shifts: List[CrewShift] = []
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            shift = CrewShift(
                crew_id=row["crew_id"].strip(),
                ambulance_id=row["ambulance_id"].strip(),
                shift_start_ts=parse_timestamp(row["shift_start_ts"]),
                shift_end_ts=parse_timestamp(row["shift_end_ts"]),
            )
            shifts.append(shift)
    return shifts


def load_calls(filepath: str) -> Dict[str, Call]:
    calls: Dict[str, Call] = {}
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_age = row["caller_reported_age"].strip()
            age = int(raw_age) if raw_age else None
            
            raw_flags = row["symptom_flags"].strip()
            flags = {fl.strip() for fl in raw_flags.split(";") if fl.strip()}
            
            call = Call(
                call_id=row["call_id"].strip(),
                call_ts=parse_timestamp(row["call_ts"]),
                latitude=Decimal(row["latitude"].strip()),
                longitude=Decimal(row["longitude"].strip()),
                complaint_category=ComplaintCategory(row["complaint_category"].strip()),
                symptom_flags=flags,
                caller_reported_age=age,
                patients=int(row["patients"].strip()),
                bpl=parse_bool(row["bpl"]),
                government_referred=parse_bool(row["government_referred"]),
            )
            calls[call.call_id] = call
    return calls
