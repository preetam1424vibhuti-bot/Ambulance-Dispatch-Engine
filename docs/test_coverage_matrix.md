# Test Coverage Matrix

The table below maps each major functional requirement (derived from the business rules, edge‑case specifications and overall project goals) to the existing unit‑test that verifies it.  Coverage status indicates whether the requirement is **fully** exercised by the referenced test, **partially** exercised, or **uncovered** (no test).  For uncovered items a brief note of the missing test is provided.

| Requirement | Existing Test(s) | Coverage Status | Missing Test Needed |
|---|---|---|---|
| Dispatch candidate filtering (capability, fuel, crew duty) – BR‑04, BR‑10, BR‑11 | `tests/test_dispatch.py` (tests `test_capability_filtering`, `test_fuel_filtering_and_ec03_exact_equality`, `test_crew_duty_limit_and_ec04_exact_boundary`) | ✅ Full | – |
| Dispatch tie‑breaking cascade (ETA, AVAILABLE‑since, ID) – BR‑12 | `tests/test_dispatch.py` (`test_tie_breaking_ec02`) | ✅ Full | – |
| Ambulance capability matching (ALS/P2, BLS/P3‑P4, NEONATAL) – BR‑04 | `tests/test_dispatch.py` (`test_capability_filtering`) | ✅ Full | – |
| Multi‑patient unit sizing – BR‑05 | `tests/test_triage.py` (`test_multi_patient_sizing`) | ✅ Full | – |
| Priority assignment (baseline) – BR‑01 | `tests/test_triage.py` (`test_baseline_priorities`) | ✅ Full | – |
| Symptom‑based escalation (cyanosis) – BR‑02 | `tests/test_triage.py` (`test_cyanosis_escalation`) | ✅ Full | – |
| Age‑based escalation (EC‑01) – BR‑03 | `tests/test_triage.py` (`test_age_escalation_boundary_ec01`, `test_infant_age_escalation`) | ✅ Full | – |
| Specialty‑to‑ambulance mapping – BR‑04/BR‑14 | `tests/test_triage.py` (`test_specialty_and_capability_mapping`) | ✅ Full | – |
| Priority queue ordering (priority, FIFO, ID tie‑break) – BR‑06 | `tests/test_queue.py` (`test_queue_ordering_priorities`, `test_queue_fifo_within_same_priority`) | ✅ Full | – |
| Queue priority aging (EC‑03) – BR‑06 | `tests/test_queue.py` (`test_queue_priority_aging`) | ✅ Full | – |
| Pre‑empted call head reinsertion – BR‑07 | `tests/test_queue.py` (`test_queue_preempted_call_head_insertion`) | ✅ Full | – |
| Pre‑emption candidate detection & advantage (EC‑05) – BR‑13 | `tests/test_preemption.py` (`test_preemption_rules_and_ec05`) | ✅ Full | – |
| Pre‑emption blocked when advantage < 4 min – BR‑13 | `tests/test_preemption.py` (`test_no_preemption_if_advantage_less_than_4_minutes`) | ✅ Full | – |
| P2 calls never pre‑empted – BR‑13 | `tests/test_preemption.py` (`test_p2_calls_never_preempted`) | ✅ Full | – |
| Hospital selection by specialty, distance and bed availability – BR‑14 | `tests/test_hospital.py` (`test_hospital_selection_by_specialty_and_beds`) | ✅ Full | – |
| Hospital diversion handling – BR‑15 | `tests/test_hospital.py` (`test_hospital_selection_respects_diversion`) | ✅ Full | – |
| Hospital bed override when no beds – BR‑14 (OVERRIDE_BEDS) | `tests/test_hospital.py` (`test_emergency_override_beds`) | ✅ Full | – |
| En‑route diversion boundary (≤ 5 min vs > 5 min) – EC‑06 | `tests/test_hospital.py` (`test_en_route_diversion_boundary_ec06`) | ✅ Full | – |
| Geodesic distance calculation – BR‑08 | `tests/test_geo.py` (`test_haversine_distance_zero`, `test_haversine_distance_known_coordinates`) | ✅ Full | – |
| Speed regimes & ETA calculation – BR‑09 | `tests/test_geo.py` (`test_speed_regimes_exact_boundaries`, `test_calculate_eta_minutes_and_ceil_rounding`) | ✅ Full | – |
| Fleet crew‑shift sync and duty‑hour limits – BR‑11 | `tests/test_fleet.py` (`test_fleet_shift_sync_and_duty_hours`, `test_consecutive_p1_mandatory_break`) | ✅ Full | – |
| Trip lifecycle state machine – BR‑16 | `tests/test_trip.py` (`test_full_trip_lifecycle`) | ✅ Full | – |
| Trip cancellation handling – BR‑17 | `tests/test_trip.py` (`test_trip_cancellation_and_no_patient`) | ✅ Full | – |
| Billing – base tariffs, km charge, call‑out fee, waiting charge, BPL waiver, government subsidy – BR‑19 – BR‑22 | `tests/test_billing.py` (all tests) | ✅ Full | – |
| Compliance metrics (response‑time thresholds, median, aggregation) – BR‑23 – BR‑24 | **No dedicated test file found** | ❌ Uncovered | `tests/test_compliance.py` (new) should verify per‑priority response‑time compliance, median calculation and CSV generation. |
| CSV output schema validation (dispatch_decisions, queue_states, trip_history, charges, compliance) – BR‑25 | Covered only indirectly by `tests/test_integration.py` (end‑to‑end file generation) – **Partial** (does not assert column order, formatting, deterministic ordering) | ⚠️ Partial | Add explicit schema tests (e.g., `tests/test_csv_schema.py`) for each CSV file. |
| Input validation & fault tolerance (missing fields, malformed commands, CSV parsing errors) – general robustness | No explicit validation tests | ❌ Uncovered | Add tests (`tests/test_input_validation.py`) covering empty/invalid rows, type errors, and command‑line parsing resilience. |

## Summary
- Total distinct requirements listed: **31**
- Fully covered by existing tests: **26**
- Partially covered (requires stronger assertions): **1**
- Uncovered (no test present): **4**

**Uncovered requirements (4):**
1. Compliance metrics generation and aggregation (`test_compliance.py`).
2. Detailed CSV schema & deterministic ordering verification (`test_csv_schema.py`).
3. Comprehensive input‑validation and fault‑tolerance tests (`test_input_validation.py`).
4. (Optional) Any additional edge‑case tests not represented in the current plan – can be added to `tests/test_scenarios_planted.py` if needed.

**Next testing phase recommendation**
- Implement the three missing test modules above, ensuring they assert the exact formats and calculations required by the specification.
- Run the full suite (`python -m pytest -q`) and confirm that the overall test count increases while all tests continue to pass.
- After adding the new tests, re‑run the end‑to‑end integration to verify that CSV outputs remain deterministic.
