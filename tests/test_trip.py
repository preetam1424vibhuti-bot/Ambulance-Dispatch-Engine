"""
Unit tests for TripCoordinator state machine transitions.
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
    Hospital,
    HospitalSpecialty,
    Priority,
)
from engine.fleet import FleetManager
from engine.hospital import HospitalManager
from engine.trip import TripCoordinator


def setup_coordinator():
    amb = Ambulance("AMB-01", AmbulanceType.ALS, "STN-1", Decimal("12.971600"), Decimal("77.594600"), Decimal("180.00"), "KA01A1")
    crew = Crew("C1", "Lead", "Para", "Driver")
    shift = CrewShift("C1", "AMB-01", datetime(2026, 10, 7, 0, 0, 0), datetime(2026, 10, 7, 12, 0, 0))
    fleet = FleetManager({"AMB-01": amb}, {"C1": crew}, [shift])

    hosp = Hospital("HSP-01", "Hosp 1", Decimal("12.980000"), Decimal("77.600000"), {"CARDIAC", "GENERAL"}, on_diversion=False)
    beds = {("HSP-01", "CARDIAC"): 5}
    hosp_mgr = HospitalManager({"HSP-01": hosp}, beds)

    return TripCoordinator(fleet, hosp_mgr), fleet, hosp_mgr


def make_call():
    return Call(
        call_id="CALL-0001",
        call_ts=datetime(2026, 10, 7, 1, 0, 0),
        latitude=Decimal("12.975000"),
        longitude=Decimal("77.595000"),
        complaint_category=ComplaintCategory.CARDIAC_ARREST,
        symptom_flags=set(),
        caller_reported_age=60,
        patients=1,
        bpl=False,
        government_referred=False,
    )


def test_full_trip_lifecycle():
    coord, fleet, hosp_mgr = setup_coordinator()
    call = make_call()
    t0 = datetime(2026, 10, 7, 1, 0, 0)
    fleet.sync_shifts_at_timestamp(t0)

    # 1. Dispatch
    trip = coord.handle_dispatch(call, 1, "AMB-01", AmbulanceType.ALS, Priority.P1, t0, "HSP-01")
    assert fleet.states["AMB-01"].status == AmbulanceStatus.DISPATCHED

    # 2. En route
    t1 = t0 + timedelta(minutes=2)
    coord.handle_en_route(call.call_id, 1, t1)
    assert fleet.states["AMB-01"].status == AmbulanceStatus.EN_ROUTE

    # 3. On scene
    t2 = t1 + timedelta(minutes=6)
    coord.handle_on_scene(call, 1, t2)
    assert fleet.states["AMB-01"].status == AmbulanceStatus.ON_SCENE
    assert trip.reached_scene is True

    # 4. Transporting
    t3 = t2 + timedelta(minutes=20)
    coord.handle_transporting(call, 1, t3, HospitalSpecialty.CARDIAC)
    assert fleet.states["AMB-01"].status == AmbulanceStatus.TRANSPORTING
    # Bed reserved
    assert hosp_mgr.get_available_beds("HSP-01", "CARDIAC") == 4
    assert trip.transport_km is not None

    # 5. At hospital
    t4 = t3 + timedelta(minutes=15)
    coord.handle_at_hospital(call.call_id, 1, t4)
    assert fleet.states["AMB-01"].status == AmbulanceStatus.AT_HOSPITAL

    # 6. Handover
    t5 = t4 + timedelta(minutes=30)
    coord.handle_handover(call.call_id, 1, t5)
    assert fleet.states["AMB-01"].status == AmbulanceStatus.HANDOVER
    assert trip.turnaround_wait_minutes == 30

    # 7. Available
    t6 = t5 + timedelta(minutes=5)
    coord.handle_available(call.call_id, 1, t6)
    assert fleet.states["AMB-01"].status == AmbulanceStatus.AVAILABLE
    assert fleet.states["AMB-01"].available_since == t6


def test_trip_cancellation_and_no_patient():
    coord, fleet, _ = setup_coordinator()
    call = make_call()
    t0 = datetime(2026, 10, 7, 1, 0, 0)
    fleet.sync_shifts_at_timestamp(t0)

    # Dispatch then Cancel
    coord.handle_dispatch(call, 1, "AMB-01", AmbulanceType.ALS, Priority.P1, t0, "HSP-01")
    affected = coord.handle_cancel(call.call_id, t0 + timedelta(minutes=3))
    assert len(affected) == 1
    assert affected[0].is_cancelled is True
    assert fleet.states["AMB-01"].status == AmbulanceStatus.AVAILABLE
