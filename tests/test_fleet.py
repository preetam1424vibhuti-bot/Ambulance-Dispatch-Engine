"""
Unit tests for FleetManager, crew shifts, duty hours, and break rules.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from engine.models import (
    Ambulance,
    AmbulanceType,
    AmbulanceStatus,
    Crew,
    CrewShift,
    Priority,
)
from engine.fleet import FleetManager


def create_test_fleet():
    amb1 = Ambulance(
        ambulance_id="AMB-01",
        ambulance_type=AmbulanceType.ALS,
        station_id="STN-1",
        base_lat=Decimal("12.971600"),
        base_lon=Decimal("77.594600"),
        fuel_range_km=Decimal("150.00"),
        registration_no="KA01A0001",
    )
    crew1 = Crew("CRW-01", "Lead1", "Para1", "Driver1")
    shift1 = CrewShift(
        crew_id="CRW-01",
        ambulance_id="AMB-01",
        shift_start_ts=datetime(2026, 10, 7, 0, 0, 0),
        shift_end_ts=datetime(2026, 10, 7, 12, 0, 0),
    )
    return FleetManager({"AMB-01": amb1}, {"CRW-01": crew1}, [shift1])


def test_fleet_shift_sync_and_duty_hours():
    fleet = create_test_fleet()
    t_during = datetime(2026, 10, 7, 6, 0, 0)
    fleet.sync_shifts_at_timestamp(t_during)

    state = fleet.states["AMB-01"]
    assert state.current_crew_id == "CRW-01"
    assert fleet.get_duty_hours_minutes("AMB-01", t_during) == 360  # 6 hours

    # After shift ends at 12:00:00 -> unstaffed (off road)
    t_after = datetime(2026, 10, 7, 12, 0, 1)
    fleet.sync_shifts_at_timestamp(t_after)
    assert state.current_crew_id is None


def test_consecutive_p1_mandatory_break():
    fleet = create_test_fleet()
    t0 = datetime(2026, 10, 7, 1, 0, 0)
    fleet.sync_shifts_at_timestamp(t0)

    # First P1 trip
    fleet.mark_dispatched("AMB-01", "CALL-0001", 1, Priority.P1, t0)
    t1 = t0 + timedelta(minutes=40)
    fleet.mark_available("AMB-01", t1)
    assert not fleet.is_on_mandatory_break("AMB-01", t1)
    assert fleet.states["AMB-01"].consecutive_p1_trips == 1

    # Second P1 trip
    t2 = t1 + timedelta(minutes=10)
    fleet.mark_dispatched("AMB-01", "CALL-0002", 1, Priority.P1, t2)
    t3 = t2 + timedelta(minutes=30)
    fleet.mark_available("AMB-01", t3)

    # Crew has completed 2 consecutive P1 trips -> 30m break triggered
    assert fleet.is_on_mandatory_break("AMB-01", t3 + timedelta(minutes=10))
    # After 30 minutes, break is over
    assert not fleet.is_on_mandatory_break("AMB-01", t3 + timedelta(minutes=31))
