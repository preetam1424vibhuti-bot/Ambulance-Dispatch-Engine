"""
P1 Pre-emption engine (BR-13, DEC-06, EC-05).
Rules:
- Only P1 calls may trigger pre-emption.
- P2 calls must NEVER be pre-empted.
- Only units currently in DISPATCHED or EN_ROUTE status may be considered.
- Only P3 or P4 assignments may be pre-empted.
- Pre-empt candidate's ETA to the P1 scene is measured from its base station.
- Comparison:
  Pre-emption condition requires an ETA advantage of at least 4 minutes compared
  to the best AVAILABLE alternative unit of any type:
      ETA_preempt <= ETA_best_available - 4
  (If no alternative unit is available at all, ETA_best_available is considered infinite,
   so pre-emption can proceed if candidate is eligible).
- The pre-empted call must return to the head of its priority in the queue.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from .models import (
    AmbulanceStatus,
    AmbulanceType,
    Call,
    Priority,
)
from .fleet import FleetManager, AmbulanceState
from .geo import haversine_distance, calculate_eta_minutes
from .queue import PriorityQueue, QueueItem
from .triage import TriageResult


@dataclass
class PreemptionCandidate:
    state: AmbulanceState
    eta_to_p1_scene: int
    assigned_call_id: str
    assigned_priority: Priority


def find_preemption_candidate(
    fleet: FleetManager,
    p1_call: Call,
    decision_ts: datetime,
    best_available_eta: Optional[int],
) -> Optional[Tuple[AmbulanceState, str, Priority, int]]:
    """
    Evaluates active units for potential pre-emption:
    - Must be ALS unit (since P1 requires ALS).
    - Status must be DISPATCHED or EN_ROUTE.
    - Assigned priority must be P3 or P4.
    - ETA from base station to P1 scene must be <= best_available_eta - 4.
    Returns: (preempted_state, displaced_call_id, displaced_priority, preempt_eta) or None.
    """
    candidates: List[PreemptionCandidate] = []

    for amb_id, state in fleet.states.items():
        # Must be actively assigned to DISPATCHED or EN_ROUTE
        if state.status not in (AmbulanceStatus.DISPATCHED, AmbulanceStatus.EN_ROUTE):
            continue
        if not state.active_assignment:
            continue

        assigned = state.active_assignment
        # Only P3 or P4 assignments may be pre-empted (P1 and P2 can never be pre-empted)
        if assigned.priority not in (Priority.P3, Priority.P4):
            continue

        # Must be ALS capable for P1
        if state.ambulance_type != AmbulanceType.ALS:
            continue

        # Measure ETA from base station to P1 scene
        d_base_p1 = haversine_distance(
            state.ambulance.base_lat, state.ambulance.base_lon, p1_call.latitude, p1_call.longitude
        )
        eta_p1 = calculate_eta_minutes(d_base_p1, decision_ts)

        # Check ETA advantage >= 4 minutes:
        # eta_p1 <= best_available_eta - 4
        if best_available_eta is not None:
            if eta_p1 > (best_available_eta - 4):
                continue

        candidates.append(
            PreemptionCandidate(
                state=state,
                eta_to_p1_scene=eta_p1,
                assigned_call_id=assigned.call_id,
                assigned_priority=assigned.priority,
            )
        )

    if not candidates:
        return None

    # Pick candidate with lowest ETA, then tie-break by ID
    candidates.sort(key=lambda c: (c.eta_to_p1_scene, c.state.ambulance_id))
    best = candidates[0]
    return best.state, best.assigned_call_id, best.assigned_priority, best.eta_to_p1_scene


def execute_preemption(
    fleet: FleetManager,
    queue: PriorityQueue,
    preempted_amb_id: str,
    p1_call: Call,
    unit_no: int,
    decision_ts: datetime,
    displaced_call: Call,
    displaced_priority: Priority,
    hospital_id: Optional[str] = None,
) -> None:
    """
    Executes the pre-emption:
    1. Returns displaced call to the head of its priority tier in queue.
    2. Reassigns the ambulance to the P1 call in DISPATCHED status.
    """
    # 1. Reinsert displaced call to queue head
    queue_item = QueueItem(
        call=displaced_call,
        priority=displaced_priority,
        promoted_once=False,
        is_preempted=True,
        reinsert_index=0,
    )
    queue.reinsert_preempted(queue_item)

    # 2. Reassign ambulance to P1 call
    fleet.mark_dispatched(
        amb_id=preempted_amb_id,
        call_id=p1_call.call_id,
        unit_no=unit_no,
        priority=Priority.P1,
        decision_ts=decision_ts,
        hospital_id=hospital_id,
    )
