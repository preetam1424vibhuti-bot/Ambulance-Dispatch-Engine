"""
Ambulance trip lifecycle coordinator.
State transitions:
DISPATCHED -> EN_ROUTE -> ON_SCENE -> TRANSPORTING -> AT_HOSPITAL -> HANDOVER -> AVAILABLE
Non-transport terminal transitions:
- CANCEL (before on-scene or on-scene) -> AVAILABLE
- NO_PATIENT (on-scene) -> AVAILABLE
Tracks trip timestamps, destination hospital, transport distances, and turnaround times.
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from .models import (
    AmbulanceStatus,
    AmbulanceType,
    Call,
    Hospital,
    HospitalSpecialty,
    Priority,
)
from .fleet import FleetManager
from .hospital import HospitalManager
from .geo import haversine_distance


@dataclass
class TripLifecycle:
    call_id: str
    unit_no: int
    ambulance_id: str
    ambulance_type: AmbulanceType
    priority: Priority
    dispatched_ts: datetime
    en_route_ts: Optional[datetime] = None
    on_scene_ts: Optional[datetime] = None
    transporting_ts: Optional[datetime] = None
    at_hospital_ts: Optional[datetime] = None
    handover_ts: Optional[datetime] = None
    available_ts: Optional[datetime] = None
    hospital_id: Optional[str] = None
    transport_km: Optional[Decimal] = None
    is_cancelled: bool = False
    cancelled_ts: Optional[datetime] = None
    is_no_patient: bool = False
    status_history: List[Tuple[str, datetime]] = field(default_factory=list)

    def add_status(self, status: str, ts: datetime):
        self.status_history.append((status, ts))

    @property
    def reached_scene(self) -> bool:
        return self.on_scene_ts is not None

    @property
    def turnaround_wait_minutes(self) -> int:
        if self.at_hospital_ts and self.handover_ts:
            diff = self.handover_ts - self.at_hospital_ts
            return max(0, int(diff.total_seconds() // 60))
        return 0


class TripCoordinator:
    def __init__(self, fleet: FleetManager, hospital_mgr: HospitalManager):
        self.fleet = fleet
        self.hospital_mgr = hospital_mgr
        # Key: (call_id, unit_no) -> TripLifecycle
        self.trips: Dict[Tuple[str, int], TripLifecycle] = {}

    def get_trip(self, call_id: str, unit_no: int) -> Optional[TripLifecycle]:
        return self.trips.get((call_id, unit_no))

    def handle_dispatch(
        self,
        call: Call,
        unit_no: int,
        ambulance_id: str,
        ambulance_type: AmbulanceType,
        priority: Priority,
        decision_ts: datetime,
        hospital_id: Optional[str],
    ) -> TripLifecycle:
        self.fleet.mark_dispatched(
            amb_id=ambulance_id,
            call_id=call.call_id,
            unit_no=unit_no,
            priority=priority,
            decision_ts=decision_ts,
            hospital_id=hospital_id,
        )
        trip = TripLifecycle(
            call_id=call.call_id,
            unit_no=unit_no,
            ambulance_id=ambulance_id,
            ambulance_type=ambulance_type,
            priority=priority,
            dispatched_ts=decision_ts,
            hospital_id=hospital_id,
        )
        trip.add_status("DISPATCHED", decision_ts)
        self.trips[(call.call_id, unit_no)] = trip
        return trip

    def handle_en_route(self, call_id: str, unit_no: int, ts: datetime) -> Optional[TripLifecycle]:
        trip = self.get_trip(call_id, unit_no)
        if not trip:
            return None
        trip.en_route_ts = ts
        trip.add_status("EN_ROUTE", ts)
        self.fleet.mark_en_route(trip.ambulance_id, ts)
        return trip

    def handle_on_scene(
        self, call: Call, unit_no: int, ts: datetime
    ) -> Optional[TripLifecycle]:
        trip = self.get_trip(call.call_id, unit_no)
        if not trip:
            return None
        trip.on_scene_ts = ts
        trip.add_status("ON_SCENE", ts)
        self.fleet.mark_on_scene(trip.ambulance_id, call.latitude, call.longitude, ts)
        return trip

    def handle_transporting(
        self, call: Call, unit_no: int, ts: datetime, specialty: HospitalSpecialty
    ) -> Optional[TripLifecycle]:
        trip = self.get_trip(call.call_id, unit_no)
        if not trip:
            return None
        trip.transporting_ts = ts
        trip.add_status("TRANSPORTING", ts)

        # Confirm or assign destination hospital
        if not trip.hospital_id:
            hosp_res = self.hospital_mgr.select_hospital(call.latitude, call.longitude, specialty)
            if hosp_res:
                trip.hospital_id = hosp_res[0].hospital_id

        # Reserve 1 hospital bed
        if trip.hospital_id:
            self.hospital_mgr.reserve_bed(trip.hospital_id, specialty.value)
            hosp = self.hospital_mgr.hospitals.get(trip.hospital_id)
            if hosp:
                # Calculate transport distance
                d = haversine_distance(call.latitude, call.longitude, hosp.latitude, hosp.longitude)
                trip.transport_km = Decimal(str(d))

        self.fleet.mark_transporting(trip.ambulance_id, trip.hospital_id or "", ts)
        return trip

    def handle_at_hospital(self, call_id: str, unit_no: int, ts: datetime) -> Optional[TripLifecycle]:
        trip = self.get_trip(call_id, unit_no)
        if not trip:
            return None
        trip.at_hospital_ts = ts
        trip.add_status("AT_HOSPITAL", ts)

        hosp = self.hospital_mgr.hospitals.get(trip.hospital_id or "")
        hosp_lat = hosp.latitude if hosp else Decimal("0.0")
        hosp_lon = hosp.longitude if hosp else Decimal("0.0")
        self.fleet.mark_at_hospital(trip.ambulance_id, hosp_lat, hosp_lon, ts)
        return trip

    def handle_handover(self, call_id: str, unit_no: int, ts: datetime) -> Optional[TripLifecycle]:
        trip = self.get_trip(call_id, unit_no)
        if not trip:
            return None
        trip.handover_ts = ts
        trip.add_status("HANDOVER", ts)
        self.fleet.mark_handover(trip.ambulance_id, ts)
        return trip

    def handle_available(self, call_id: str, unit_no: int, ts: datetime) -> Optional[TripLifecycle]:
        trip = self.get_trip(call_id, unit_no)
        if not trip:
            return None
        trip.available_ts = ts
        trip.add_status("AVAILABLE", ts)
        self.fleet.mark_available(trip.ambulance_id, ts)
        return trip

    def handle_cancel(self, call_id: str, ts: datetime) -> List[TripLifecycle]:
        """Caller cancels call."""
        affected: List[TripLifecycle] = []
        for (cid, uno), trip in list(self.trips.items()):
            if cid == call_id and not trip.is_cancelled:
                trip.is_cancelled = True
                trip.cancelled_ts = ts
                trip.add_status("CANCELLED", ts)
                # If unit had not reached available, release back to available
                self.fleet.mark_available(trip.ambulance_id, ts)
                affected.append(trip)
        return affected

    def handle_no_patient(self, call_id: str, ts: datetime) -> List[TripLifecycle]:
        """Crew arrived on scene and found no patient."""
        affected: List[TripLifecycle] = []
        for (cid, uno), trip in list(self.trips.items()):
            if cid == call_id and not trip.is_no_patient:
                trip.is_no_patient = True
                trip.add_status("NO_PATIENT", ts)
                self.fleet.mark_available(trip.ambulance_id, ts)
                affected.append(trip)
        return affected
