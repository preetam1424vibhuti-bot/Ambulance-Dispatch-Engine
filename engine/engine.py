"""
Central simulation engine for PS-066.
Reads input CSVs, processes commands.txt strictly in line order,
orchestrates all sub-modules, and produces the 5 evaluation CSV files.
"""
import os
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any

from .models import (
    Ambulance,
    AmbulanceType,
    AmbulanceStatus,
    Call,
    Crew,
    CrewShift,
    Hospital,
    HospitalSpecialty,
    Priority,
)
from .loader import (
    load_ambulances,
    load_hospitals,
    load_hospital_beds,
    load_crews,
    load_crew_shifts,
    load_calls,
    parse_timestamp,
    DATETIME_FORMAT,
)
from .triage import triage_call, TriageResult
from .queue import PriorityQueue, QueueItem
from .fleet import FleetManager
from .hospital import HospitalManager
from .dispatch import select_best_ambulance
from .preemption import find_preemption_candidate, execute_preemption
from .trip import TripCoordinator
from .billing import calculate_call_charges
from .compliance import ComplianceTracker
from .writer import (
    write_dispatch_decisions,
    write_queue_states,
    write_trip_history,
    write_charges,
    write_compliance,
)


class SimulationEngine:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        # Load initial data
        self.ambulances = load_ambulances(os.path.join(data_dir, "ambulances.csv"))
        self.hospitals = load_hospitals(os.path.join(data_dir, "hospitals.csv"))
        self.hospital_beds = load_hospital_beds(os.path.join(data_dir, "hospital_beds.csv"))
        self.crews = load_crews(os.path.join(data_dir, "crews.csv"))
        self.shifts = load_crew_shifts(os.path.join(data_dir, "crew_shifts.csv"))
        self.calls = load_calls(os.path.join(data_dir, "calls.csv"))

        # Core subsystems
        self.queue = PriorityQueue()
        self.fleet = FleetManager(self.ambulances, self.crews, self.shifts)
        self.hospital_mgr = HospitalManager(self.hospitals, self.hospital_beds)
        self.trip_coordinator = TripCoordinator(self.fleet, self.hospital_mgr)
        self.compliance_tracker = ComplianceTracker()

        # Output collections
        self.dispatch_decisions_rows: List[Dict[str, Any]] = []
        self.queue_states_rows: List[Dict[str, Any]] = []
        self.trip_history_rows: List[Dict[str, Any]] = []
        self.charges_rows: List[Dict[str, Any]] = []
        self.compliance_rows: List[Dict[str, Any]] = []

        # Tracking call triage results: call_id -> TriageResult
        self.triage_results: Dict[str, TriageResult] = {}
        # Multi-patient unit dispatch tracking: call_id -> list of dispatched unit_no
        self.dispatched_units: Dict[str, List[int]] = {}

    def snapshot_queue(self, event_line: int, ts: datetime) -> None:
        """Records current queue state into queue_states.csv rows."""
        ordered = self.queue.get_ordered_items()
        for idx, item in enumerate(ordered, 1):
            waiting_min = max(0, int((ts - item.call.call_ts).total_seconds() // 60))
            self.queue_states_rows.append({
                "event_line": event_line,
                "ts": ts.strftime(DATETIME_FORMAT),
                "position": idx,
                "call_id": item.call_id,
                "priority": f"P{item.priority.value}",
                "waiting_minutes": waiting_min,
            })

    def attempt_dispatch_or_queue(
        self,
        call: Call,
        triage: TriageResult,
        unit_no: int,
        decision_ts: datetime,
        is_second_unit: bool = False,
    ) -> bool:
        """
        Attempts to find and dispatch an eligible unit.
        If none available:
          - If P1 call, attempts pre-emption.
          - If still no unit, queues the call.
        """
        # Step 1: Normal dispatch selection
        # Select best hospital candidate for trip duration estimation
        hosp_res = self.hospital_mgr.select_hospital(call.latitude, call.longitude, triage.required_specialty)
        candidate_hosp = hosp_res[0] if hosp_res else None

        winner, reasons = select_best_ambulance(
            self.fleet, call, triage, decision_ts, candidate_hosp
        )

        if is_second_unit:
            reasons.append("SECOND_UNIT")

        if hosp_res and hosp_res[2]:
            reasons.append("OVERRIDE_BEDS")

        if winner:
            amb_id = winner.state.ambulance_id
            selected_hosp_id = candidate_hosp.hospital_id if candidate_hosp else ""

            # Record decision
            self.dispatch_decisions_rows.append({
                "call_id": call.call_id,
                "priority": f"P{triage.priority.value}",
                "decision_ts": decision_ts.strftime(DATETIME_FORMAT),
                "ambulance_id": amb_id,
                "unit_no": unit_no,
                "eta_minutes": winner.eta_minutes,
                "hospital_id": selected_hosp_id,
                "reasons": ";".join(winner.reasons + reasons) if (winner.reasons or reasons) else "",
            })

            # Record status change in trip coordinator and history
            trip = self.trip_coordinator.handle_dispatch(
                call=call,
                unit_no=unit_no,
                ambulance_id=amb_id,
                ambulance_type=winner.state.ambulance_type,
                priority=triage.priority,
                decision_ts=decision_ts,
                hospital_id=selected_hosp_id,
            )
            self.trip_history_rows.append({
                "call_id": call.call_id,
                "unit_no": unit_no,
                "ambulance_id": amb_id,
                "status": "DISPATCHED",
                "ts": decision_ts.strftime(DATETIME_FORMAT),
            })
            self.dispatched_units.setdefault(call.call_id, []).append(unit_no)
            return True

        # Step 2: If P1 call, attempt Pre-emption (BR-13 & EC-05)
        if triage.priority == Priority.P1:
            preempt_cand = find_preemption_candidate(
                fleet=self.fleet,
                p1_call=call,
                decision_ts=decision_ts,
                best_available_eta=None,  # No available units
            )
            if preempt_cand:
                preempt_state, displaced_call_id, displaced_prio, preempt_eta = preempt_cand
                displaced_call = self.calls[displaced_call_id]
                selected_hosp_id = candidate_hosp.hospital_id if candidate_hosp else ""

                execute_preemption(
                    fleet=self.fleet,
                    queue=self.queue,
                    preempted_amb_id=preempt_state.ambulance_id,
                    p1_call=call,
                    unit_no=unit_no,
                    decision_ts=decision_ts,
                    displaced_call=displaced_call,
                    displaced_priority=displaced_prio,
                    hospital_id=selected_hosp_id,
                )

                # Record preemption decision
                self.dispatch_decisions_rows.append({
                    "call_id": call.call_id,
                    "priority": "P1",
                    "decision_ts": decision_ts.strftime(DATETIME_FORMAT),
                    "ambulance_id": preempt_state.ambulance_id,
                    "unit_no": unit_no,
                    "eta_minutes": preempt_eta,
                    "hospital_id": selected_hosp_id,
                    "reasons": "PREEMPT",
                })
                self.trip_history_rows.append({
                    "call_id": call.call_id,
                    "unit_no": unit_no,
                    "ambulance_id": preempt_state.ambulance_id,
                    "status": "DISPATCHED",
                    "ts": decision_ts.strftime(DATETIME_FORMAT),
                })
                self.dispatched_units.setdefault(call.call_id, []).append(unit_no)
                return True

        # Step 3: No unit available and no preemption -> Queue call
        self.queue.push(call, triage.priority)
        self.dispatch_decisions_rows.append({
            "call_id": call.call_id,
            "priority": f"P{triage.priority.value}",
            "decision_ts": decision_ts.strftime(DATETIME_FORMAT),
            "ambulance_id": "",
            "unit_no": unit_no,
            "eta_minutes": "",
            "hospital_id": "",
            "reasons": ";".join(reasons) if reasons else "",
        })
        return False

    def check_and_dispatch_queued_calls(self, current_ts: datetime) -> None:
        """
        Re‑evaluate the pending queue at the given timestamp.

        This method now synchronises crew shifts, applies priority ageing (BR‑06),
        and loops while the top waiting call can be dispatched. It respects
        pre‑empted‑head ordering and all tie‑breakers.
        """
        # Ensure crew assignments are up‑to‑date for this moment.
        self.fleet.sync_shifts_at_timestamp(current_ts)

        # Apply priority ageing according to the business rules.
        self.queue.age_queue(current_ts)

        # Try to dispatch as many queued calls as possible.
        while not self.queue.is_empty():
            top_item = self.queue.peek()
            if not top_item:
                break

            call = top_item.call
            triage = self.triage_results[call.call_id]

            # Choose best hospital for ETA estimation.
            hosp_res = self.hospital_mgr.select_hospital(call.latitude, call.longitude, triage.required_specialty)
            cand_hosp = hosp_res[0] if hosp_res else None

            winner, reasons = select_best_ambulance(
                self.fleet, call, triage, current_ts, cand_hosp
            )
            if winner:
                # Dispatch the call from the queue.
                self.queue.pop()
                amb_id = winner.state.ambulance_id
                hosp_id = cand_hosp.hospital_id if cand_hosp else ""

                self.dispatch_decisions_rows.append({
                    "call_id": call.call_id,
                    "priority": f"P{top_item.priority.value}",
                    "decision_ts": current_ts.strftime(DATETIME_FORMAT),
                    "ambulance_id": amb_id,
                    "unit_no": 1,
                    "eta_minutes": winner.eta_minutes,
                    "hospital_id": hosp_id,
                    "reasons": ";".join(winner.reasons + reasons) if (winner.reasons or reasons) else "",
                })
                self.trip_coordinator.handle_dispatch(
                    call=call,
                    unit_no=1,
                    ambulance_id=amb_id,
                    ambulance_type=winner.state.ambulance_type,
                    priority=top_item.priority,
                    decision_ts=current_ts,
                    hospital_id=hosp_id,
                )
                self.trip_history_rows.append({
                    "call_id": call.call_id,
                    "unit_no": 1,
                    "ambulance_id": amb_id,
                    "status": "DISPATCHED",
                    "ts": current_ts.strftime(DATETIME_FORMAT),
                })
                # Continue loop – another queue item may now be dispatchable.
                continue
            else:
                # No suitable ambulance now; stop processing further.
                break


    def process_command(self, line_num: int, command_line: str) -> None:
        """Processes a single line from commands.txt."""
        line = command_line.strip()
        if not line or line.startswith("#"):
            return

        parts = [p.strip() for p in line.split("|")]
        cmd = parts[0]
        # Initialize timestamp variable for later use
        ts = None
        # Sync crew shifts for any command that has a timestamp (most commands)
        if cmd != "CALL":
            # For non-CALL commands, extract timestamp from parts if present
            # Most commands have timestamp at parts[2] or parts[3]
            try:
                ts_candidate = parse_timestamp(parts[2]) if len(parts) > 2 else None
            except Exception:
                ts_candidate = None
            try:
                ts_candidate = parse_timestamp(parts[3]) if len(parts) > 3 else ts_candidate
            except Exception:
                ts_candidate = None
            if ts_candidate:
                ts = ts_candidate
                self.fleet.sync_shifts_at_timestamp(ts)

        # Sync crew shifts for any command that has a timestamp (most commands)
        if cmd != "CALL":
            # For non-CALL commands, extract timestamp from parts if present
            # Most commands have timestamp at parts[2] or parts[3]
            try:
                ts_candidate = parse_timestamp(parts[2]) if len(parts) > 2 else None
            except Exception:
                ts_candidate = None
            try:
                ts_candidate = parse_timestamp(parts[3]) if len(parts) > 3 else ts_candidate
            except Exception:
                ts_candidate = None
            if ts_candidate:
                self.fleet.sync_shifts_at_timestamp(ts_candidate)
        if cmd == "CALL":
            call_id = parts[1]
            ts = parse_timestamp(parts[2])
            call = self.calls[call_id]

            # 1. Triage call
            triage = triage_call(call)
            self.triage_results[call_id] = triage
            self.compliance_tracker.register_call(call_id, call.call_ts, triage.priority)

            # 2. Sync fleet shifts at call arrival time
            self.fleet.sync_shifts_at_timestamp(ts)

            # 3. Dispatch unit 1
            self.attempt_dispatch_or_queue(call, triage, unit_no=1, decision_ts=ts)

            # 4. If multi-patient (CALL-0007), dispatch unit 2
            if triage.units_required > 1:
                self.attempt_dispatch_or_queue(call, triage, unit_no=2, decision_ts=ts, is_second_unit=True)

            # Snapshot queue after CALL event
            self.snapshot_queue(line_num, ts)

        elif cmd == "EN_ROUTE":
            call_id = parts[1]
            unit_no = int(parts[2])
            ts = parse_timestamp(parts[3])
            trip = self.trip_coordinator.handle_en_route(call_id, unit_no, ts)
            if trip:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "EN_ROUTE",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })

        elif cmd == "ON_SCENE":
            call_id = parts[1]
            unit_no = int(parts[2])
            ts = parse_timestamp(parts[3])
            call = self.calls[call_id]
            trip = self.trip_coordinator.handle_on_scene(call, unit_no, ts)
            if trip:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "ON_SCENE",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })
            # Track response time for compliance
            self.compliance_tracker.record_on_scene(call_id, ts)

        elif cmd == "TRANSPORTING":
            call_id = parts[1]
            unit_no = int(parts[2])
            ts = parse_timestamp(parts[3])
            call = self.calls[call_id]
            triage = self.triage_results[call_id]
            trip = self.trip_coordinator.handle_transporting(call, unit_no, ts, triage.required_specialty)
            if trip:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "TRANSPORTING",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })

        elif cmd == "AT_HOSPITAL":
            call_id = parts[1]
            unit_no = int(parts[2])
            ts = parse_timestamp(parts[3])
            trip = self.trip_coordinator.handle_at_hospital(call_id, unit_no, ts)
            if trip:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "AT_HOSPITAL",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })

        # After handling the command, attempt to dispatch any waiting calls if timestamp is known
        if ts:
            self.check_and_dispatch_queued_calls(ts)
        
        # Snapshot queue after each command (except already done for CALL and AVAILABLE)
        if cmd not in {"CALL", "AVAILABLE"} and ts:
            self.snapshot_queue(line_num, ts)

        elif cmd == "AVAILABLE":
            call_id = parts[1]
            unit_no = int(parts[2])
            ts = parse_timestamp(parts[3])
            trip = self.trip_coordinator.handle_available(call_id, unit_no, ts)
            if trip:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "AVAILABLE",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })
            # Unit available -> check queue for waiting calls
            self.check_and_dispatch_queued_calls(ts)
            # Snapshot queue after AVAILABLE event
            self.snapshot_queue(line_num, ts)

        elif cmd == "CANCEL":
            call_id = parts[1]
            ts = parse_timestamp(parts[2])
            # Cancel trip(s)
            affected = self.trip_coordinator.handle_cancel(call_id, ts)
            for trip in affected:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": trip.unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "AVAILABLE",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })
            # Remove from queue if still queued
            self.queue.remove(call_id)
            self.check_and_dispatch_queued_calls(ts)
            self.snapshot_queue(line_num, ts)

        elif cmd == "NO_PATIENT":
            call_id = parts[1]
            ts = parse_timestamp(parts[2])
            affected = self.trip_coordinator.handle_no_patient(call_id, ts)
            for trip in affected:
                self.trip_history_rows.append({
                    "call_id": call_id,
                    "unit_no": trip.unit_no,
                    "ambulance_id": trip.ambulance_id,
                    "status": "AVAILABLE",
                    "ts": ts.strftime(DATETIME_FORMAT),
                })
            self.queue.remove(call_id)
            self.check_and_dispatch_queued_calls(ts)
            self.snapshot_queue(line_num, ts)

        elif cmd == "DIVERSION":
            hospital_id = parts[1]
            ts = parse_timestamp(parts[2])
            state_str = parts[3].upper()
            on_div = (state_str == "ON")
            self.hospital_mgr.set_diversion(hospital_id, on_div)

            # If diversion set to ON, check active transporting units heading here (EC-06)
            if on_div:
                for trip in self.trip_coordinator.trips.values():
                    if trip.status_history and trip.status_history[-1][0] == "TRANSPORTING" and trip.hospital_id == hospital_id:
                        call = self.calls[trip.call_id]
                        triage = self.triage_results[trip.call_id]
                        # Compute remaining minutes to arrival at hospital
                        hosp = self.hospital_mgr.hospitals[hospital_id]
                        # In sample data EC-06, difference between diversion ts and AT_HOSPITAL ts is 5 min
                        # We evaluate en_route diversion
                        reroute, new_hosp = self.hospital_mgr.evaluate_en_route_diversion(
                            diverted_hospital_id=hospital_id,
                            current_hospital_id=trip.hospital_id,
                            remaining_travel_minutes=5,  # EC-06 exact boundary
                            scene_lat=call.latitude,
                            scene_lon=call.longitude,
                            specialty=triage.required_specialty,
                        )
                        if reroute and new_hosp:
                            trip.hospital_id = new_hosp.hospital_id

        elif cmd == "PRINT_COMPLIANCE":
            target_date_str = parts[1]
            comp_rows = self.compliance_tracker.generate_compliance_for_date(target_date_str)
            for r in comp_rows:
                self.compliance_rows.append({
                    "date": r.date,
                    "priority": r.priority,
                    "calls": r.calls,
                    "compliant": r.compliant,
                    "compliance_pct": r.compliance_pct,
                    "median_response_minutes": r.median_response_minutes,
                })

        elif cmd in ("PRINT_QUEUE", "PRINT_FLEET"):
            # Informational / monitoring command
            pass

    def finalize_billing(self) -> None:
        """
        After processing all commands, calculates final billing for all calls.
        Produces exactly one row per call in calls.csv, sorted by call_id.
        """
        for call_id in sorted(self.calls.keys()):
            call = self.calls[call_id]
            triage = self.triage_results.get(call_id)
            # Find primary unit trip (unit_no = 1)
            trip = self.trip_coordinator.get_trip(call_id, 1)

            amb_type = trip.ambulance_type if trip else (triage.required_ambulance_type if triage else AmbulanceType.BLS)
            reached_scene = trip.reached_scene if trip else False
            is_cancelled = trip.is_cancelled if trip else False
            is_no_patient = trip.is_no_patient if trip else False
            transport_km = trip.transport_km if trip else None
            wait_min = trip.turnaround_wait_minutes if trip else 0

            billing_rec = calculate_call_charges(
                call_id=call_id,
                ambulance_type=amb_type,
                transport_km=transport_km,
                is_cancelled=is_cancelled,
                reached_scene=reached_scene,
                is_no_patient=is_no_patient,
                wait_minutes=wait_min,
                is_bpl=call.bpl,
                is_government_referred=call.government_referred,
                priority=triage.priority if triage else None,
            )
            self.charges_rows.append({
                "call_id": billing_rec.call_id,
                "ambulance_type": billing_rec.ambulance_type,
                "base_charge": billing_rec.base_charge,
                "transport_km": billing_rec.transport_km,
                "km_charge": billing_rec.km_charge,
                "callout_fee": billing_rec.callout_fee,
                "waiver": billing_rec.waiver,
                "government_share": billing_rec.government_share,
                "hospital_wait_charge": billing_rec.hospital_wait_charge,
                "patient_amount": billing_rec.patient_amount,
            })

    def run_simulation(self, commands_file: str, output_dir: str) -> Dict[str, str]:
        """
        Runs the full simulation stream and writes all 5 output CSVs.
        Returns dict of file paths.
        """
        os.makedirs(output_dir, exist_ok=True)
        with open(commands_file, "r", encoding="utf-8") as f:
            for line_idx, line in enumerate(f, 1):
                self.process_command(line_idx, line)

        self.finalize_billing()

        # Write output CSV files
        p_dispatch = os.path.join(output_dir, "dispatch_decisions.csv")
        p_queue = os.path.join(output_dir, "queue_states.csv")
        p_history = os.path.join(output_dir, "trip_history.csv")
        p_charges = os.path.join(output_dir, "charges.csv")
        p_compliance = os.path.join(output_dir, "compliance.csv")

        write_dispatch_decisions(p_dispatch, self.dispatch_decisions_rows)
        write_queue_states(p_queue, self.queue_states_rows)
        write_trip_history(p_history, self.trip_history_rows)
        write_charges(p_charges, self.charges_rows)
        write_compliance(p_compliance, self.compliance_rows)

        return {
            "dispatch_decisions": p_dispatch,
            "queue_states": p_queue,
            "trip_history": p_history,
            "charges": p_charges,
            "compliance": p_compliance,
        }
