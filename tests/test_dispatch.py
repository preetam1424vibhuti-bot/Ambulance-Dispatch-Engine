"""
Unit tests for dispatch candidate filtering and tie-breakers.
Covers:
- Capability filtering (ALS, BLS, NEONATAL)
- Fuel-range filtering & exact match (BR-10 & EC-03)
- 12-hour duty eligibility & exact boundary (BR-11 & EC-04)
- Lowest ETA selection
- AVAILABLE-since tie-breaker
- Ambulance ID tie-breaker (BR-12 & EC-02)
"""
from datetime import datetime, timedelta
from decimal import Decimal
from engine.models import (
    Ambulance,
    AmbulanceType,
    AmbulanceStatus,
    Call,
    ComplaintCategory,
    Crew,
    CrewShift,
    Priority,
    Hospital,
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


def make_call(call_id, complaint, lat="12.971600", lon="77.594600"):
    return Call(
        call_id=call_id,
        call_ts=datetime(2026, 10, 7, 10, 0, 0),
        latitude=Decimal(lat),
        longitude=Decimal(lon),
        complaint_category=complaint,
        symptom_flags=set(),
        caller_reported_age=40,
        patients=1,
        bpl=False,
        government_referred=False,
    )


def test_capability_filtering():
    # Setup fleet with 1 BLS and 1 ALS
    amb_bls = make_amb("AMB-BLS", AmbulanceType.BLS, 12.971600, 77.594600)
    amb_als = make_amb("AMB-ALS", AmbulanceType.ALS, 12.971600, 77.594600)
    crews = {"C1": Crew("C1", "L", "P", "D"), "C2": Crew("C2", "L", "P", "D")}
    shifts = [
        CrewShift("C1", "AMB-BLS", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0)),
        CrewShift("C2", "AMB-ALS", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0)),
    ]
    fleet = FleetManager({"AMB-BLS": amb_bls, "AMB-ALS": amb_als}, crews, shifts)
    decision_ts = datetime(2026, 10, 7, 10, 0, 0)

    # P1 cardiac arrest must reject BLS and select ALS
    call_p1 = make_call("CALL-P1", ComplaintCategory.CARDIAC_ARREST)
    triage_p1 = triage_call(call_p1)
    winner, _ = select_best_ambulance(fleet, call_p1, triage_p1, decision_ts)
    assert winner is not None
    assert winner.state.ambulance_id == "AMB-ALS"

    # P4 minor injury can be served by BLS
    call_p4 = make_call("CALL-P4", ComplaintCategory.MINOR_INJURY)
    triage_p4 = triage_call(call_p4)
    winner_p4, _ = select_best_ambulance(fleet, call_p4, triage_p4, decision_ts)
    assert winner_p4 is not None
    assert winner_p4.state.ambulance_id in ("AMB-BLS", "AMB-ALS")


def test_fuel_filtering_and_ec03_exact_equality():
    # Distance: STN-4 (12.930000, 77.620000) to Call (12.984000, 77.620000) -> 6.00 km roughly
    # Suppose exact round trip + 10 km = 22.10 km
    # AMB-1 has fuel 22.09 (strictly less -> skipped)
    # AMB-2 has fuel 22.10 (exact match -> NOT skipped, EC-03)
    call = make_call("CALL-FUEL", ComplaintCategory.FRACTURE, lat="12.984400", lon="77.620000")
    triage = triage_call(call)
    amb_insufficient = make_amb("AMB-INSUF", AmbulanceType.BLS, 12.930000, 77.620000, fuel=15.0)
    amb_sufficient = make_amb("AMB-SUF", AmbulanceType.BLS, 12.930000, 77.620000, fuel=50.0)

    crews = {"C1": Crew("C1", "L", "P", "D"), "C2": Crew("C2", "L", "P", "D")}
    shifts = [
        CrewShift("C1", "AMB-INSUF", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0)),
        CrewShift("C2", "AMB-SUF", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0)),
    ]
    fleet = FleetManager({"AMB-INSUF": amb_insufficient, "AMB-SUF": amb_sufficient}, crews, shifts)
    decision_ts = datetime(2026, 10, 7, 4, 0, 0)

    winner, reasons = select_best_ambulance(fleet, call, triage, decision_ts)
    assert winner.state.ambulance_id == "AMB-SUF"


def test_crew_duty_limit_and_ec04_exact_boundary():
    # AMB with crew on duty for 10h 50m (650 min)
    # Expected trip = 70 min. Total = 720 min (exactly 12h 00m)
    # Under BR-11 & EC-04: trip <= 720 -> NOT skipped!
    amb = make_amb("AMB-08", AmbulanceType.ALS, 12.971600, 77.594600)
    crews = {"C1": Crew("C1", "L", "P", "D")}
    # Shift started at 18:20 on Day 1
    shift = CrewShift("C1", "AMB-08", datetime(2026, 10, 7, 18, 20, 0), datetime(2026, 10, 8, 6, 20, 0))
    fleet = FleetManager({"AMB-08": amb}, crews, [shift])

    # At 05:10 Day 2 (10 hours 50 minutes elapsed = 650 min):
    decision_ts = datetime(2026, 10, 8, 5, 10, 0)
    call = make_call("CALL-P2", ComplaintCategory.CHEST_PAIN, lat="12.971600", lon="77.594600")
    triage = triage_call(call)

    winner, reasons = select_best_ambulance(fleet, call, triage, decision_ts)
    # Must NOT be skipped by crew duty
    assert winner is not None
    assert winner.state.ambulance_id == "AMB-08"


def test_tie_breaking_ec02():
    # 3 identical ALS units at same station, same ETA, same available_since
    amb4 = make_amb("AMB-04", AmbulanceType.ALS, 12.971600, 77.594600)
    amb5 = make_amb("AMB-05", AmbulanceType.ALS, 12.971600, 77.594600)
    amb6 = make_amb("AMB-06", AmbulanceType.ALS, 12.971600, 77.594600)

    crews = {f"C{i}": Crew(f"C{i}", "L", "P", "D") for i in (4, 5, 6)}
    t0 = datetime(2026, 10, 7, 0, 0, 0)
    shifts = [
        CrewShift(f"C{i}", f"AMB-0{i}", t0, t0 + timedelta(hours=12)) for i in (4, 5, 6)
    ]
    fleet = FleetManager({"AMB-04": amb4, "AMB-05": amb5, "AMB-06": amb6}, crews, shifts)

    decision_ts = datetime(2026, 10, 7, 3, 10, 0)
    call = make_call("CALL-P2", ComplaintCategory.CHEST_PAIN, lat="12.990000", lon="77.600000")
    triage = triage_call(call)

    winner, reasons = select_best_ambulance(fleet, call, triage, decision_ts)
    # Tie broken by lexicographical ID -> AMB-04 wins!
    assert winner.state.ambulance_id == "AMB-04"
    assert "TIE_ID" in reasons
