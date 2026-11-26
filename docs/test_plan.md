# Comprehensive Test Plan (PS-066)

**Project:** Ambulance Dispatch and Priority Queueing Engine  
**Domain:** Healthcare – Emergency Services  
**Team:** T028  

This test plan defines the testing strategy for verifying every business rule (BR-01 through BR-25), every planted edge case (EC-01 through EC-08), extra traps, and boundary conditions. All automated tests will be executed via `pytest`.

---

## 1. Test Suite Structure

The test suite will reside in `tests/` and be organized into modular test files:
- `tests/test_geo.py`: Distance and ETA verification.
- `tests/test_triage.py`: Triage priorities, symptom escalation, and age boundary rules.
- `tests/test_queue.py`: Multi-tier priority queue ordering and pre-emption re-insertion.
- `tests/test_selection.py`: Ambulance capability, fuel filtering, duty hour limits, and tie-breakers.
- `tests/test_hospital.py`: Specialty matching, bed reservation, and diversion handling.
- `tests/test_trip.py`: Complete state machine lifecycle, cancellations, and no-patient outcomes.
- `tests/test_billing.py`: Decimal financial calculations, base tariffs, distance charges, waivers, and wait penalties.
- `tests/test_compliance.py`: Response time metrics, target thresholds, and median computations.
- `tests/test_scenarios_planted.py`: Dedicated verification of all 8 planted edge cases and extra traps.
- `tests/test_integration.py`: End-to-end execution of `commands.txt` validating generated CSV outputs.

---

## 2. Business Rule Test Coverage Matrix

| Rule | Description | Target Test Function | Key Assertion |
|---|---|---|---|
| **BR-01** | Baseline clinical priority | `test_baseline_priorities()` | Verify `CARDIAC_ARREST` $\to$ P1, `CHEST_PAIN` $\to$ P2, `FRACTURE` $\to$ P3, `MINOR_INJURY` $\to$ P4. |
| **BR-02** | Cyanosis symptom escalation | `test_cyanosis_escalation()` | `BREATHING_DIFFICULTY` without flag $\to$ P3; with `CYANOSIS` $\to$ P1. |
| **BR-03** | Age vulnerability escalation | `test_age_escalation_boundaries()` | Age 74 $\to$ P4; Age 75 $\to$ P3 (EC-01); Age 76 $\to$ P3; Age 0 $\to$ P3; Age empty $\to$ P4. |
| **BR-04** | Capability matching | `test_ambulance_capability_matching()` | P1/P2 require ALS; NEONATAL requires NEONATAL; BLS cannot take P1/P2; ALS can take P3 if idle. |
| **BR-05** | Multi-patient unit count | `test_multi_patient_sizing()` | 1 patient $\to$ 1 unit; 2-3 patients $\to$ 2 units; 4 patients $\to$ 2 units (CALL-0007). |
| **BR-06** | Priority queue ordering | `test_queue_ordering()` | P1 precedes P2; earlier `call_ts` precedes later within same priority; `call_id` tie-breaker. |
| **BR-07** | Pre-emption queue reinsertion| `test_queue_preemption_reinsertion()` | Pre-empted P3 call returns to the head of P3, keeping original timestamp. |
| **BR-08** | Haversine distance | `test_haversine_distance()` | Known coordinates match formula with $R=6371.0\text{ km}$, rounded to 2 decimal places. |
| **BR-09** | Speed regimes & ETA | `test_speed_regimes_and_eta()` | Day speed (25 km/h) vs Night speed (35 km/h) + 2 min buffer; ceil applied. |
| **BR-10** | Fuel feasibility filter | `test_fuel_feasibility()` | Skips when fuel $< 2d + 10$; passes when fuel $\ge 2d + 10$ (EC-03). |
| **BR-11** | Crew shift & 12h duty limit | `test_crew_shift_and_duty_limit()` | Rejects when shift expired or total expected trip duration $> 12$h; allows exact 12h (EC-04). |
| **BR-12** | Selection tie-breaking | `test_selection_tie_breaker_cascade()`| Lowest ETA $\to$ longest idle (`available_since`) $\to$ lexicographical `ambulance_id` (EC-02). |
| **BR-13** | P1 Pre-emption | `test_preemption_advantage()` | Preempts when ETA $\le \text{ETA}_{\text{alt}} - 4$; does not preempt if advantage $< 4$ min (EC-05). |
| **BR-14** | Hospital & bed selection | `test_hospital_selection_and_beds()` | Routes to nearest matching specialty with beds $> 0$; decrements bed upon transport. |
| **BR-15** | Hospital diversion | `test_hospital_diversion_boundary()` | Re-routes if remaining $> 5$ min; continues to destination if remaining $\le 5$ min (EC-06). |
| **BR-16** | Trip state transitions | `test_trip_state_machine()` | Dispatched $\to$ En Route $\to$ On Scene $\to$ Transporting $\to$ At Hospital $\to$ Handover $\to$ Available. |
| **BR-17** | Cancellation fee rules | `test_cancellation_billing()` | Cancel before scene $\to$ ₹ 0; cancel at/after scene $\to$ ₹ 500 (EC-07). |
| **BR-18** | No-patient outcome | `test_no_patient_fee()` | Transitions to available; assesses ₹ 500 callout fee unless waived by government policy. |
| **BR-19** | Base & km tariffs | `test_base_and_km_charges()` | ALS ₹2000, BLS ₹1000, Neonatal ₹3000; km $> 10$ billed at ₹25/km using `Decimal`. |
| **BR-20** | Call-out fee calculation | `test_callout_fee()` | ₹ 500 applied strictly on no-patient and on-scene cancellations. |
| **BR-21** | Hospital wait penalties | `test_hospital_turnaround_billing()` | $\le 30$m wait $\to$ ₹ 0; 31m wait $\to$ ₹ 200 (EC-08); 46m wait $\to$ ₹ 400. |
| **BR-22** | Waivers and subsidies | `test_bpl_and_government_waivers()` | BPL $\to$ 100% waiver; Gov referred $\to$ 50% copay / 100% no-patient fee waiver. |
| **BR-23** | Response time thresholds | `test_response_thresholds()` | P1 (8m), P2 (15m), P3 (30m), P4 (60m). |
| **BR-24** | Compliance aggregation | `test_compliance_report_generation()`| Aggregates compliant count, percentage, and median response time per date/priority. |
| **BR-25** | Deterministic CSV outputs | `test_csv_output_compliance()` | Exact column count, column names, sorting, and data conventions. |

---

## 3. Planted Edge Cases Test Plan

### Test Case EC-01: Age 75 Boundary Escalation
- **Input Data:** `calls.csv row 3` (Age 75, `MINOR_INJURY`) and `row 4` (Age 76, `FEVER`).
- **Expected Outcome:** Both calls escalated from baseline P4 to **P3**.

### Test Case EC-02: Ambulance Selection Triple Tie
- **Input Data:** `calls.csv row 6` (P2 chest pain at 03:10, STN-2).
- **Setup:** AMB-04, AMB-05, AMB-06 share STN-2, have identical ETA and identical `available_since` (00:00:00).
- **Expected Outcome:** AMB-04 selected by lexicographical tie-break (`AMB-04 < AMB-05 < AMB-06`). Reason: `TIE_ID`.

### Test Case EC-03: Fuel Exact Match
- **Input Data:** `calls.csv row 8` (P3 fracture, distance 6.05 km from STN-4). AMB-10 fuel range = $22.10\text{ km}$.
- **Calculation:** Round trip + buffer $= 2 \times 6.05 + 10.00 = 22.10\text{ km}$.
- **Expected Outcome:** AMB-10 has fuel range exactly equal to required buffer $\implies$ NOT skipped; selected for dispatch.

### Test Case EC-04: Crew 12-Hour Duty Exact Boundary
- **Input Data:** `calls.csv row 93` (P2 call at 05:10 Day 2). AMB-08 with CRW-20 (shift started at 18:20 Day 1).
- **Elapsed Duty:** 10 hours 50 minutes.
- **Expected Trip:** 17 min (scene) + 20 min (on-scene) + 18 min (hospital) + 15 min (handover) = 70 minutes.
- **Total Duty:** 10h 50m + 70m = exactly 12h 00m (720 minutes).
- **Expected Outcome:** Does not exceed 12h $\implies$ AMB-08 is NOT skipped (`CREW_SKIP` not triggered).

### Test Case EC-05: Pre-emption with Exact 4-Minute Advantage
- **Input Data:** `calls.csv row 92` (P1 cardiac arrest at 02:15 Day 2).
- **Setup:** AMB-08 is en route to a P3 call (row 91 dispatched at 02:13). Best available alternative unit has ETA $T$ minutes; AMB-08 has ETA $T - 4$ minutes.
- **Expected Outcome:** Pre-emption triggers because ETA advantage is $\ge 4$ minutes. AMB-08 reassigned to P1 (`reason: PREEMPT`). P3 call returned to the head of the P3 queue.

### Test Case EC-06: Hospital Diversion Boundary at Exactly 5 Minutes
- **Input Data:** `calls.csv row 9` (Trauma transport at 05:00 Day 1).
- **Setup:** Hospital HSP-03 goes on diversion at 05:22:00. The unit's AT_HOSPITAL time is 05:27:00 (remaining time = exactly 5 minutes).
- **Expected Outcome:** "More than 5 minutes away" is false. The unit is NOT re-routed; it proceeds to HSP-03.

### Test Case EC-07: Cancellation at Exact ON_SCENE Timestamp
- **Input Data:** `commands.txt lines 31-32` (`ON_SCENE` at 02:38:00, `CANCEL` at 02:38:00 for CALL-0005).
- **Expected Outcome:** Classified as cancelled on-scene $\implies$ ₹ 500 callout fee billed.

### Test Case EC-08: Turnaround Waiting Charge Boundary (30 min vs 31 min)
- **Input Data:**
  - Transport 1 (`CALL-0083`): `AT_HOSPITAL` 00:35:00 $\to$ `HANDOVER` 01:05:00 (exactly 30 minutes).
  - Transport 2 (`CALL-0084`): `AT_HOSPITAL` 01:01:00 $\to$ `HANDOVER` 01:32:00 (exactly 31 minutes).
- **Expected Outcome:**
  - CALL-0083: Waiting charge = ₹ 0.00.
  - CALL-0084: Waiting charge = ₹ 200.00 (1 chargeable 15-minute block).

---

## 4. Extra Traps Test Coverage

1. **BPL Patient Total Waiver:** Verify CALL-0001 (BPL = `true`) results in `waiver` equal to full charge and `patient_amount = 0.00`.
2. **Cyanosis Symptom Escalation:** Verify CALL-0002 (`BREATHING_DIFFICULTY` with `CYANOSIS`) triaged as P1.
3. **Multi-Patient 2-Unit Sizing:** Verify CALL-0007 (4 patients) dispatches two units (`unit_no=1` and `unit_no=2`).
4. **Government-Referred No-Patient Waiver:** Verify CALL-0010 (Gov-referred, ends in `NO_PATIENT`) waives the ₹ 500 callout fee (`patient_amount = 0.00`).
5. **Infant Age 0 Escalation:** Verify CALL-0011 (Age 0, P4 complaint) escalated to P3.

---

## 5. Input Validation & Fault Tolerance Tests

- Empty/missing fields in CSVs (`symptom_flags`, `caller_reported_age`).
- Malformed command arguments or unexpected trailing whitespace.
- Shift wrap-around and boundary conditions for night/day transition (07:59:59 to 08:00:00 and 19:59:59 to 20:00:00).
- Queue starvation and dispatch recovery when units become available.
