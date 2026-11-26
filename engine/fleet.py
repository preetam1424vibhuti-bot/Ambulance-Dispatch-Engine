"""
Fleet state and crew duty tracker.
Requirements:
- Track ambulance states (AVAILABLE, DISPATCHED, EN_ROUTE, ON_SCENE, TRANSPORTING, AT_HOSPITAL, HANDOVER).
- Track AVAILABLE-since timestamps for idle tie-breaking.
- Track crew assignments and active shifts from crew_shifts.csv.
- Track duty hours per crew (maximum 12 hours = 720 minutes elapsed from shift start).
- Track consecutive P1 trips and break requirements:
  * If a crew completes 2 consecutive P1 trips, they require a 30-minute rest break before next dispatch.
- Handle crew-change events (updating current active crew when shift changes).
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Set
from .models import (
    Ambulance,
    AmbulanceStatus,
    AmbulanceType,
    Crew,
    CrewShift,
    Priority,
)


@dataclass
class ActiveAssignment:
    call_id: str
    unit_no: int
    priority: Priority
    dispatched_ts: datetime
    status: AmbulanceStatus
    hospital_id: Optional[str] = None


@dataclass
class AmbulanceState:
    ambulance: Ambulance
    status: AmbulanceStatus = AmbulanceStatus.AVAILABLE
    current_lat: Decimal = Decimal("0.0")
    current_lon: Decimal = Decimal("0.0")
    available_since: datetime = field(default_factory=lambda: datetime(2026, 10, 7, 0, 0, 0))
    current_crew_id: Optional[str] = None
    shift_start_ts: Optional[datetime] = None
    shift_end_ts: Optional[datetime] = None
    active_assignment: Optional[ActiveAssignment] = None
    consecutive_p1_trips: int = 0
    mandatory_break_until: Optional[datetime] = None

    @property
    def ambulance_id(self) -> str:
        return self.ambulance.ambulance_id

    @property
    def ambulance_type(self) -> AmbulanceType:
        return self.ambulance.ambulance_type

    @property
    def station_id(self) -> str:
        return self.ambulance.station_id

    @property
    def fuel_range_km(self) -> Decimal:
        return self.ambulance.fuel_range_km


class FleetManager:
    def __init__(
        self,
        ambulances: Dict[str, Ambulance],
        crews: Dict[str, Crew],
        shifts: List[CrewShift],
    ):
        self.ambulances = ambulances
        self.crews = crews
        self.shifts = sorted(shifts, key=lambda s: s.shift_start_ts)
        self.states: Dict[str, AmbulanceState] = {}

        # Initialize ambulance states
        for amb_id, amb in ambulances.items():
            self.states[amb_id] = AmbulanceState(
                ambulance=amb,
                status=AmbulanceStatus.AVAILABLE,
                current_lat=amb.base_lat,
                current_lon=amb.base_lon,
                available_since=datetime(2026, 10, 7, 0, 0, 0),
                current_crew_id=None,
                shift_start_ts=None,
                shift_end_ts=None,
            )

    def sync_shifts_at_timestamp(self, current_ts: datetime) -> None:
        """
        Updates crew assignments for all ambulances at the given timestamp.
        If an ambulance is in [shift_start_ts, shift_end_ts), assign that crew.
        If shift changes, reset consecutive P1 counter and break timer for the new crew.
        If no active shift covers current_ts, crew is None (ambulance off the road).
        """
        for amb_id, state in self.states.items():
            active_shift: Optional[CrewShift] = None
            for s in self.shifts:
                if s.ambulance_id == amb_id and s.shift_start_ts <= current_ts < s.shift_end_ts:
                    active_shift = s
                    break

            if active_shift:
                if state.current_crew_id != active_shift.crew_id:
                    # Crew change event!
                    state.current_crew_id = active_shift.crew_id
                    state.shift_start_ts = active_shift.shift_start_ts
                    state.shift_end_ts = active_shift.shift_end_ts
                    state.consecutive_p1_trips = 0
                    state.mandatory_break_until = None
            else:
                # No active shift -> off road
                state.current_crew_id = None
                state.shift_start_ts = None
                state.shift_end_ts = None

    def get_duty_hours_minutes(self, amb_id: str, current_ts: datetime) -> int:
        """Calculate elapsed minutes of duty for the current crew on this ambulance."""
        state = self.states[amb_id]
        if not state.shift_start_ts:
            return 0
        elapsed = current_ts - state.shift_start_ts
        return max(0, int(elapsed.total_seconds() // 60))

    def mark_dispatched(
        self,
        amb_id: str,
        call_id: str,
        unit_no: int,
        priority: Priority,
        decision_ts: datetime,
        hospital_id: Optional[str] = None,
    ) -> None:
        state = self.states[amb_id]
        state.status = AmbulanceStatus.DISPATCHED
        state.active_assignment = ActiveAssignment(
            call_id=call_id,
            unit_no=unit_no,
            priority=priority,
            dispatched_ts=decision_ts,
            status=AmbulanceStatus.DISPATCHED,
            hospital_id=hospital_id,
        )

    def mark_en_route(self, amb_id: str, ts: datetime) -> None:
        state = self.states[amb_id]
        state.status = AmbulanceStatus.EN_ROUTE
        if state.active_assignment:
            state.active_assignment.status = AmbulanceStatus.EN_ROUTE

    def mark_on_scene(self, amb_id: str, scene_lat: Decimal, scene_lon: Decimal, ts: datetime) -> None:
        state = self.states[amb_id]
        state.status = AmbulanceStatus.ON_SCENE
        state.current_lat = scene_lat
        state.current_lon = scene_lon
        if state.active_assignment:
            state.active_assignment.status = AmbulanceStatus.ON_SCENE

    def mark_transporting(self, amb_id: str, hospital_id: str, ts: datetime) -> None:
        state = self.states[amb_id]
        state.status = AmbulanceStatus.TRANSPORTING
        if state.active_assignment:
            state.active_assignment.status = AmbulanceStatus.TRANSPORTING
            state.active_assignment.hospital_id = hospital_id

    def mark_at_hospital(self, amb_id: str, hosp_lat: Decimal, hosp_lon: Decimal, ts: datetime) -> None:
        state = self.states[amb_id]
        state.status = AmbulanceStatus.AT_HOSPITAL
        state.current_lat = hosp_lat
        state.current_lon = hosp_lon
        if state.active_assignment:
            state.active_assignment.status = AmbulanceStatus.AT_HOSPITAL

    def mark_handover(self, amb_id: str, ts: datetime) -> None:
        state = self.states[amb_id]
        state.status = AmbulanceStatus.HANDOVER
        if state.active_assignment:
            state.active_assignment.status = AmbulanceStatus.HANDOVER

    def mark_available(self, amb_id: str, ts: datetime) -> None:
        """
        Unit returns to service at its base station.
        Updates consecutive P1 trips and break requirements.
        """
        state = self.states[amb_id]
        last_priority = state.active_assignment.priority if state.active_assignment else None

        state.status = AmbulanceStatus.AVAILABLE
        state.current_lat = state.ambulance.base_lat
        state.current_lon = state.ambulance.base_lon
        state.available_since = ts
        state.active_assignment = None

        # Check consecutive P1 trips
        if last_priority == Priority.P1:
            state.consecutive_p1_trips += 1
            if state.consecutive_p1_trips >= 2:
                # 30-minute mandatory break
                state.mandatory_break_until = ts + timedelta(minutes=30)
                state.consecutive_p1_trips = 0
        else:
            state.consecutive_p1_trips = 0

    def is_on_mandatory_break(self, amb_id: str, current_ts: datetime) -> bool:
        state = self.states[amb_id]
        if state.mandatory_break_until and current_ts < state.mandatory_break_until:
            return True
        return False
