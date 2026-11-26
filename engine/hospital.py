"""
Hospital selection, bed allocation, and diversion tracking (BR-14, BR-15, EC-06).
Rules:
- Hospitals support specific specialties (CARDIAC, STROKE, TRAUMA, OBSTETRIC, NEONATAL, GENERAL).
- Hospital selection criteria:
  1. Must match required specialty.
  2. Must not be on DIVERSION (state at dispatch time).
  3. Must have available beds > 0 for that specialty.
  4. Nearest hospital by Haversine distance from the scene.
  5. Tie-breaker: Lexicographical hospital_id.
- Bed reservation & release:
  * When patient is transported, 1 bed is reserved/consumed.
  * If trip is cancelled during transport, the bed is released.
- Emergency Bed Override (OVERRIDE_BEDS):
  * If all non-diverted matching hospitals have 0 beds, the nearest matching hospital is selected with reason OVERRIDE_BEDS.
- En-route Diversion (EC-06):
  * When a hospital declares DIVERSION, active units transporting towards it are evaluated.
  * If the ambulance is strictly MORE than 5 minutes away (> 5 min) from its expected arrival (AT_HOSPITAL),
    it is re-routed to the next nearest eligible hospital.
  * If it is 5 minutes or less (<= 5 min, including exactly 5 min), no re-route occurs (EC-06).
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple

from .models import Hospital, HospitalBed, HospitalSpecialty
from .geo import haversine_distance, calculate_eta_minutes


class HospitalManager:
    def __init__(
        self,
        hospitals: Dict[str, Hospital],
        beds: Dict[Tuple[str, str], int],
    ):
        self.hospitals: Dict[str, Hospital] = hospitals
        self.diversion_status: Dict[str, bool] = {
            hid: h.on_diversion for hid, h in hospitals.items()
        }
        # (hospital_id, specialty) -> beds_available
        self.beds: Dict[Tuple[str, str], int] = dict(beds)

    def set_diversion(self, hospital_id: str, on_diversion: bool) -> None:
        """Update diversion status for a hospital."""
        if hospital_id in self.diversion_status:
            self.diversion_status[hospital_id] = on_diversion

    def is_on_diversion(self, hospital_id: str) -> bool:
        return self.diversion_status.get(hospital_id, False)

    def get_available_beds(self, hospital_id: str, specialty: str) -> int:
        return self.beds.get((hospital_id, specialty), 0)

    def reserve_bed(self, hospital_id: str, specialty: str) -> bool:
        """Reserve 1 bed for transport. Decrements count."""
        curr = self.get_available_beds(hospital_id, specialty)
        if curr > 0:
            self.beds[(hospital_id, specialty)] = curr - 1
            return True
        return False

    def release_bed(self, hospital_id: str, specialty: str) -> None:
        """Release 1 bed (e.g. if cancelled after reserving)."""
        curr = self.get_available_beds(hospital_id, specialty)
        self.beds[(hospital_id, specialty)] = curr + 1

    def select_hospital(
        self,
        scene_lat: Decimal,
        scene_lon: Decimal,
        specialty: HospitalSpecialty,
    ) -> Optional[Tuple[Hospital, float, bool]]:
        """
        Selects the best eligible hospital:
        - Matches required specialty.
        - Not on diversion.
        - Has beds_available > 0 for that specialty.
        - Nearest by Haversine distance.
        - Tie-breaker: hospital_id ascending.
        Returns: (Hospital, distance_km, is_override_beds) or None if no matching hospital exists.
        """
        spec_str = specialty.value
        candidates_with_beds: List[Tuple[float, str, Hospital]] = []
        candidates_no_beds: List[Tuple[float, str, Hospital]] = []

        for hid, hosp in self.hospitals.items():
            if spec_str not in hosp.specialties:
                continue
            if self.is_on_diversion(hid):
                continue

            dist = haversine_distance(scene_lat, scene_lon, hosp.latitude, hosp.longitude)
            if self.get_available_beds(hid, spec_str) > 0:
                candidates_with_beds.append((dist, hid, hosp))
            else:
                candidates_no_beds.append((dist, hid, hosp))

        if candidates_with_beds:
            candidates_with_beds.sort(key=lambda c: (c[0], c[1]))
            best_dist, _, best_hosp = candidates_with_beds[0]
            return best_hosp, best_dist, False

        # Fallback: Emergency Bed Override (OVERRIDE_BEDS)
        if candidates_no_beds:
            candidates_no_beds.sort(key=lambda c: (c[0], c[1]))
            best_dist, _, best_hosp = candidates_no_beds[0]
            return best_hosp, best_dist, True

        return None

    def evaluate_en_route_diversion(
        self,
        diverted_hospital_id: str,
        current_hospital_id: str,
        remaining_travel_minutes: int,
        scene_lat: Decimal,
        scene_lon: Decimal,
        specialty: HospitalSpecialty,
    ) -> Tuple[bool, Optional[Hospital]]:
        """
        Evaluates whether an en-route transport must be re-routed when hospital goes on diversion (BR-15, EC-06):
        - Only applies if the ambulance was heading to diverted_hospital_id.
        - Re-route condition: remaining_travel_minutes > 5 (strictly greater than 5 minutes).
        - If remaining_travel_minutes <= 5: NO re-route (proceed to original hospital).
        Returns: (should_reroute, new_hospital)
        """
        if current_hospital_id != diverted_hospital_id:
            return False, None

        if remaining_travel_minutes <= 5:
            # 5 minutes or less away: do NOT re-route (EC-06)
            return False, None

        # Remaining > 5 minutes: find alternative eligible hospital
        res = self.select_hospital(scene_lat, scene_lon, specialty)
        if res:
            new_hosp, _, _ = res
            return True, new_hosp
        return False, None
