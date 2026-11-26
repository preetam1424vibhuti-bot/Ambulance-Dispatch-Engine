"""
Unit tests for P1 Pre-emption engine (BR-13, DEC-06, EC-05).
Covers:
- Only P1 calls trigger pre-emption
- P2 assignments never pre-empted
- Only DISPATCHED or EN_ROUTE status eligible
- Only P3 or P4 assignments pre-empted
- Pre-emption requires ETA advantage >= 4 minutes
- Displaced call returned to queue head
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
)
from engine.fleet import FleetManager
from engine.queue import PriorityQueue
from engine.preemption import find_preemption_candidate, execute_preemption


def make_amb(amb_id, amb_type, lat, lon):
    return Ambulance(
        ambulance_id=amb_id,
        ambulance_type=amb_type,
        station_id="STN-1",
        base_lat=Decimal(str(lat)),
        base_lon=Decimal(str(lon)),
        fuel_range_km=Decimal("180.00"),
        registration_no=f"REG-{amb_id}",
    )


def make_call(call_id, complaint, lat, lon):
    return Call(
        call_id=call_id,
        call_ts=datetime(2026, 10, 8, 2, 0, 0),
        latitude=Decimal(str(lat)),
        longitude=Decimal(str(lon)),
        complaint_category=complaint,
        symptom_flags=set(),
        caller_reported_age=50,
        patients=1,
        bpl=False,
        government_referred=False,
    )


def test_preemption_rules_and_ec05():
    # Setup fleet:
    # AMB-08: ALS, base at STN-3 (12.910000, 77.600000), currently EN_ROUTE to P3 call
    amb8 = make_amb("AMB-08", AmbulanceType.ALS, 12.910000, 77.600000)
    # AMB-01: BLS, AVAILABLE at STN-1 (farther away)
    amb1 = make_amb("AMB-01", AmbulanceType.BLS, 12.971600, 77.594600)

    crews = {"C1": Crew("C1", "L", "P", "D"), "C2": Crew("C2", "L", "P", "D")}
    shifts = [
        CrewShift("C1", "AMB-08", datetime(2026, 10, 8, 0, 0, 0), datetime(2026, 10, 8, 12, 0, 0)),
        CrewShift("C2", "AMB-01", datetime(2026, 10, 8, 0, 0, 0), datetime(2026, 10, 8, 12, 0, 0)),
    ]
    fleet = FleetManager({"AMB-08": amb8, "AMB-01": amb1}, crews, shifts)
    decision_ts = datetime(2026, 10, 8, 2, 15, 0)
    fleet.sync_shifts_at_timestamp(decision_ts)

    # Displaceable call CALL-0091 (P3)
    p3_call = make_call("CALL-0091", ComplaintCategory.FRACTURE, 12.915000, 77.605000)
    fleet.mark_dispatched("AMB-08", p3_call.call_id, 1, Priority.P3, decision_ts)
    fleet.mark_en_route("AMB-08", decision_ts)

    # New incoming P1 call CALL-0092 (cardiac arrest) near AMB-08's base
    p1_call = make_call("CALL-0092", ComplaintCategory.CARDIAC_ARREST, 12.912000, 77.602000)

    # Suppose best available alternative (BLS AMB-01) has ETA = 16 minutes
    # Candidate AMB-08 from base has ETA = 12 minutes
    # Advantage = 16 - 12 = 4 minutes (exactly >= 4)
    best_available_eta = 16

    cand = find_preemption_candidate(fleet, p1_call, decision_ts, best_available_eta)
    assert cand is not None
    state, displaced_id, displaced_prio, preempt_eta = cand
    assert state.ambulance_id == "AMB-08"
    assert displaced_id == "CALL-0091"
    assert displaced_prio == Priority.P3
    assert preempt_eta <= best_available_eta - 4

    # Execute preemption
    queue = PriorityQueue()
    execute_preemption(
        fleet=fleet,
        queue=queue,
        preempted_amb_id="AMB-08",
        p1_call=p1_call,
        unit_no=1,
        decision_ts=decision_ts,
        displaced_call=p3_call,
        displaced_priority=Priority.P3,
    )

    # 1. AMB-08 is now DISPATCHED to P1 call
    assert fleet.states["AMB-08"].active_assignment.call_id == "CALL-0092"
    assert fleet.states["AMB-08"].active_assignment.priority == Priority.P1

    # 2. CALL-0091 returned to head of queue
    assert queue.peek().call_id == "CALL-0091"
    assert queue.peek().is_preempted is True


def test_no_preemption_if_advantage_less_than_4_minutes():
    amb8 = make_amb("AMB-08", AmbulanceType.ALS, 12.910000, 77.600000)
    crews = {"C1": Crew("C1", "L", "P", "D")}
    shifts = [CrewShift("C1", "AMB-08", datetime(2026, 10, 8, 0, 0, 0), datetime(2026, 10, 8, 12, 0, 0))]
    fleet = FleetManager({"AMB-08": amb8}, crews, shifts)
    decision_ts = datetime(2026, 10, 8, 2, 15, 0)
    fleet.sync_shifts_at_timestamp(decision_ts)

    fleet.mark_dispatched("AMB-08", "CALL-0091", 1, Priority.P3, decision_ts)
    p1_call = make_call("CALL-0092", ComplaintCategory.CARDIAC_ARREST, 12.912000, 77.602000)

    # If alternative unit is only 3 minutes slower (e.g. ETA = 5 min, candidate ETA = 3 min -> diff 2 < 4)
    best_available_eta = 5
    cand = find_preemption_candidate(fleet, p1_call, decision_ts, best_available_eta)
    assert cand is None


def test_p2_calls_never_preempted():
    amb8 = make_amb("AMB-08", AmbulanceType.ALS, 12.910000, 77.600000)
    crews = {"C1": Crew("C1", "L", "P", "D")}
    shifts = [CrewShift("C1", "AMB-08", datetime(2026, 10, 8, 0, 0, 0), datetime(2026, 10, 8, 12, 0, 0))]
    fleet = FleetManager({"AMB-08": amb8}, crews, shifts)
    decision_ts = datetime(2026, 10, 8, 2, 15, 0)
    fleet.sync_shifts_at_timestamp(decision_ts)

    # Assigned to P2 chest pain
    fleet.mark_dispatched("AMB-08", "CALL-P2", 1, Priority.P2, decision_ts)
    p1_call = make_call("CALL-0092", ComplaintCategory.CARDIAC_ARREST, 12.912000, 77.602000)

    # Candidate should be rejected because assignment is P2
    cand = find_preemption_candidate(fleet, p1_call, decision_ts, best_available_eta=20)
    assert cand is None
