"""
Ambulance selection policy and constraint filtering.
Selection pipeline order:
1. Status eligibility (must be AVAILABLE, staffed by active crew, and not on mandatory break).
2. Capability filtering (ALS required for P1/P2; NEONATAL for NEONATAL_DISTRESS; BLS for P3/P4; ALS allowed for P3/P4 if idle).
3. Fuel range filtering (fuel_range_km >= (2 * distance_base_to_scene) + 10.00).
4. Crew-hour eligibility (elapsed duty + expected trip <= 12 hours / 720 minutes).
5. ETA calculation (lowest ETA wins).
6. Tie-breaker 1: Longest idle (earliest available_since timestamp).
7. Tie-breaker 2: Ambulance ID (lexicographical order, e.g. AMB-04 before AMB-05).
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Set

from .models import (
    Ambulance,
    AmbulanceStatus,
    AmbulanceType,
    Call,
    Priority,
    ComplaintCategory,
    Hospital,
    HospitalSpecialty,
)
from .fleet import FleetManager, AmbulanceState
from .geo import haversine_distance, calculate_eta_minutes
from .triage import TriageResult


@dataclass
class CandidateEvaluation:
    state: AmbulanceState
    distance_km: float
    eta_minutes: int
    reasons: List[str] = field(default_factory=list)


@dataclass
class DispatchResult:
    call_id: str
    unit_no: int
    priority: Priority
    decision_ts: datetime
    ambulance_id: Optional[str]
    eta_minutes: Optional[int]
    hospital_id: Optional[str]
    reasons: List[str]


def estimate_trip_duration_minutes(
    scene_eta: int,
    scene_lat: Decimal,
    scene_lon: Decimal,
    hospital: Optional[Hospital],
    decision_ts: datetime,
) -> int:
    """
    Estimates total trip duration for 12-hour duty limit check (BR-11 & EC-04):
    Expected trip = ETA_scene + 20 min (scene) + ETA_hospital + 15 min (handover).
    """
    scene_time_minutes = 20
    handover_time_minutes = 15

    if hospital:
        d_hosp = haversine_distance(scene_lat, scene_lon, hospital.latitude, hospital.longitude)
        eta_hosp = calculate_eta_minutes(d_hosp, decision_ts)
    else:
        # Default nominal transport ETA if no hospital identified
        eta_hosp = 15

    return scene_eta + scene_time_minutes + eta_hosp + handover_time_minutes


def is_capability_compatible(call_priority: Priority, call_complaint: ComplaintCategory, amb_type: AmbulanceType) -> bool:
    """
    Capability rule (BR-04):
    - NEONATAL_DISTRESS requires NEONATAL.
    - Other calls cannot use NEONATAL (strictly dedicated).
    - P1 and P2 require ALS. (BLS cannot take P1/P2).
    - P3 and P4 require BLS, but ALS may serve P3/P4 if available.
    """
    if call_complaint == ComplaintCategory.NEONATAL_DISTRESS:
        return amb_type == AmbulanceType.NEONATAL

    if amb_type == AmbulanceType.NEONATAL:
        return False

    if call_priority in (Priority.P1, Priority.P2):
        return amb_type == AmbulanceType.ALS

    # P3 or P4: BLS is primary, ALS is permitted as backup
    return amb_type in (AmbulanceType.BLS, AmbulanceType.ALS)


def select_best_ambulance(
    fleet: FleetManager,
    call: Call,
    triage: TriageResult,
    decision_ts: datetime,
    nearest_hospital: Optional[Hospital] = None,
) -> Tuple[Optional[CandidateEvaluation], List[str]]:
    """
    Evaluates fleet and selects the optimal ambulance following the exact priority cascade:
    Filters:
      1. Available & active crew & not on mandatory break
      2. Capability match (CAPABILITY)
      3. Fuel range filter (FUEL_SKIP)
      4. 12-hour crew shift duty limit (CREW_SKIP)
    Ranking:
      5. Lowest ETA
      6. Longest idle (earliest available_since timestamp)
      7. Lexicographical ambulance_id tie-breaker
    """
    # Ensure active shifts are updated to current decision_ts
    fleet.sync_shifts_at_timestamp(decision_ts)

    candidates: List[CandidateEvaluation] = []
    overall_rejection_codes: List[str] = []

    for amb_id, state in fleet.states.items():
        # 1. Availability check
        if state.status != AmbulanceStatus.AVAILABLE:
            continue
        if state.current_crew_id is None:
            # Off the road (unstaffed)
            continue
        if fleet.is_on_mandatory_break(amb_id, decision_ts):
            overall_rejection_codes.append("CREW_BREAK")
            continue

        # 2. Capability check
        if not is_capability_compatible(triage.priority, call.complaint_category, state.ambulance_type):
            overall_rejection_codes.append("CAPABILITY")
            continue

        # Calculate distance and ETA from base station to scene
        d_base_scene = haversine_distance(
            state.ambulance.base_lat, state.ambulance.base_lon, call.latitude, call.longitude
        )

        # 3. Fuel Range Filter (BR-10 & EC-03)
        # Required fuel: 2 * distance + 10 km
        required_fuel = Decimal(str(round(2.0 * d_base_scene + 10.00, 2)))
        if state.fuel_range_km < required_fuel:
            overall_rejection_codes.append("FUEL_SKIP")
            continue

        eta_scene = calculate_eta_minutes(d_base_scene, decision_ts)

        # 4. Crew-Hour Eligibility (BR-11 & EC-04)
        elapsed_duty_minutes = fleet.get_duty_hours_minutes(amb_id, decision_ts)
        expected_trip_minutes = estimate_trip_duration_minutes(
            eta_scene, call.latitude, call.longitude, nearest_hospital, decision_ts
        )
        # Limit is 12 hours = 720 minutes. Skip only if strictly > 720.
        if (elapsed_duty_minutes + expected_trip_minutes) > 720:
            overall_rejection_codes.append("CREW_SKIP")
            continue

        cand = CandidateEvaluation(
            state=state,
            distance_km=d_base_scene,
            eta_minutes=eta_scene,
            reasons=[],
        )
        candidates.append(cand)

    if not candidates:
        return None, sorted(list(set(overall_rejection_codes)))

    # Ranking cascade:
    # 1. ETA minutes (ascending)
    # 2. available_since (ascending -> earlier timestamp means idle longer)
    # 3. ambulance_id (ascending lexicographical)
    candidates.sort(
        key=lambda c: (
            c.eta_minutes,
            c.state.available_since,
            c.state.ambulance_id,
        )
    )

    winner = candidates[0]
    win_reasons: List[str] = []

    # Check why winner won over others for logging reasons:
    if len(candidates) > 1:
        runner_up = candidates[1]
        if winner.eta_minutes == runner_up.eta_minutes:
            if winner.state.available_since < runner_up.state.available_since:
                win_reasons.append("TIE_AVAILABLE_SINCE")
            elif winner.state.available_since == runner_up.state.available_since:
                win_reasons.append("TIE_ID")

    winner.reasons = win_reasons
    return winner, win_reasons
