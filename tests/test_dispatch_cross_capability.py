"""
Test cross‑capability dispatch rules (BR‑04).
Ensures an ALS unit can be assigned to a P3 call when no BLS unit
is available and there is no higher‑priority call pending.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from engine.models import (
    Ambulance,
    AmbulanceType,
    AmbulanceStatus,
    Call,
    ComplaintCategory,
    Crew,
    CrewShift,
    Priority,
)
from engine.fleet import FleetManager
from engine.triage import triage_call
from engine.dispatch import select_best_ambulance


def make_amb(amb_id, amb_type, lat, lon, fuel=150.0):
    return Ambulance(
        ambulance_id=amb_id,
        ambulance_type=amb_type,
        station_id="STN-1",
        base_lat=Decimal(str(lat)),
        base_lon=Decimal(str(lon)),
        fuel_range_km=Decimal(str(fuel)),
        registration_no=f"REG-{amb_id}",
    )


def make_call(call_id, complaint, ts=datetime(2026, 10, 7, 10, 0, 0)):
    return Call(
        call_id=call_id,
        call_ts=ts,
        latitude=Decimal("12.971600"),
        longitude=Decimal("77.594600"),
        complaint_category=complaint,
        symptom_flags=set(),
        caller_reported_age=40,
        patients=1,
        bpl=False,
        government_referred=False,
    )


def test_als_can_serve_p3_when_no_bls_available():
    # One ALS unit, no BLS units in fleet.
    amb = make_amb("AMB-ALS", AmbulanceType.ALS, 12.971600, 77.594600)
    crew = {"C1": Crew("C1", "L", "P", "D")}
    shift = [CrewShift("C1", "AMB-ALS", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0))]
    fleet = FleetManager({"AMB-ALS": amb}, crew, shift)
    call = make_call("CALL-P3", ComplaintCategory.FRACTURE)
    triage = triage_call(call)  # should be P3
    decision_ts = datetime(2026, 10, 7, 10, 0, 0)
    winner, _ = select_best_ambulance(fleet, call, triage, decision_ts)
    assert winner is not None
    assert winner.state.ambulance_id == "AMB-ALS"


def test_bls_cannot_serve_p1_even_if_als_unavailable():
    # Only a BLS unit present. P1 call should be skipped.
    amb = make_amb("AMB-BLS", AmbulanceType.BLS, 12.971600, 77.594600)
    crew = {"C1": Crew("C1", "L", "P", "D")}
    shift = [CrewShift("C1", "AMB-BLS", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0))]
    fleet = FleetManager({"AMB-BLS": amb}, crew, shift)
    call = make_call("CALL-P1", ComplaintCategory.CARDIAC_ARREST)
    triage = triage_call(call)  # should be P1
    decision_ts = datetime(2026, 10, 7, 10, 0, 0)
    winner, reasons = select_best_ambulance(fleet, call, triage, decision_ts)
    # No candidate should be found; winner is None and reason should contain BLS_SKIP or similar.
    assert winner is None
    # Verify that the reason mentions capability filtering.
    assert any("CAPABILITY" in r for r in reasons)
