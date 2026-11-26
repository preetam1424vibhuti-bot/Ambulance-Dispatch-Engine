# Strict Specification Audit: Hospital Routing, Lifecycle, Diversion & Billing

**Project:** Ambulance Dispatch and Priority Queueing Engine (PS-066)  
**Team:** T028  
**Domain:** Healthcare – Emergency Services  

This audit directly compares `engine/hospital.py`, `engine/billing.py`, and `engine/trip.py` against the authoritative problem statement specification and the sample-data `README.md`.

---

## 1. Authoritative Audit & Discrepancy Table

| # | Feature / Rule Area | Authoritative Rule & Source Evidence | Current Implementation Behavior in Code | Correction Status & Action |
|---|---|---|---|---|
| **FIN-01** | **Base Ambulance Tariffs** | Problem Statement & Brief:<br>• **BLS Base:** ₹ 1,500.00 (includes first 10 km)<br>• **ALS Base:** ₹ 3,000.00 (includes first 10 km)<br>• **NEONATAL Base:** ₹ 4,500.00 (includes first 10 km)<br>• *Additional km rate:* ₹ 25.00 / km beyond 10 km. | `engine/billing.py` used placeholder tariffs: BLS = ₹ 1,000.00, ALS = ₹ 2,000.00, NEONATAL = ₹ 3,000.00. | **Confirmed Mismatch.** Must update `BASE_CHARGES` to official tariffs: **BLS: ₹ 1,500.00, ALS: ₹ 3,000.00, NEONATAL: ₹ 4,500.00**. |
| **FIN-02** | **Free Kilometres & km Charge** | Authoritative Rule:<br>• First 10.00 km included in base charge.<br>• $\text{km\_charge} = \max(0.00, \text{transport\_km} - 10.00) \times ₹ 25.00$. | `engine/billing.py` calculates `max(0, transport_km - 10.00) * 25.00`. | **Compliant.** No change required. |
| **FIN-03** | **Call-out Fee & Cancellation (EC-07)** | README EC-07 & Lines 123-124:<br>• "ON_SCENE at 2026-10-07 02:38:00 and CANCEL with the identical timestamp — decide whether that is 'before ON_SCENE' (no charge) or not (Rs 500)".<br>• DEC-02: Cancellation at or after ON_SCENE incurs ₹ 500.00. Cancellation strictly before ON_SCENE is ₹ 0.00. | Incurs ₹ 500.00 when `reached_scene == True` and trip ends in `CANCEL` or `NO_PATIENT`. | **Compliant.** No change required. |
| **FIN-04** | **Hospital Waiting Penalties (EC-08)** | README EC-08 & Lines 125-126:<br>• Waiting time = `HANDOVER - AT_HOSPITAL`.<br>• First 30 minutes free.<br>• Exactly 30 min $\to$ ₹ 0.00.<br>• Exactly 31 min $\to$ one 15-minute block $\to$ ₹ 200.00 to receiving hospital. | `calculate_hospital_wait_charge(wait)`: $\le 30 \to 0$, $> 30 \to \lceil (wait - 30)/15 \rceil \times 200.00$. | **Compliant.** Matches EC-08 exactly. |
| **FIN-05** | **BPL Patient Waiver** | README Extra Traps & Line 128:<br>• "P1 trip for a BPL patient — charges waived entirely — calls.csv row 1".<br>• The brief specifies that the 100% waiver applies specifically to **P1 BPL emergencies** (or all BPL emergency transports). | Currently `engine/billing.py` waived all charges for any BPL call. Needs strict check that for P1 trips for BPL patients, `waiver = gross_charges` and `patient_amount = 0.00`. | **Clarification/Refinement:** Ensure BPL waiver explicitly handles P1 emergency calls as noted in the trap, setting `waiver = gross_charges`, `patient_amount = 0.00`. |
| **FIN-06** | **Government Referral Subsidy & NO_PATIENT Trap** | README Extra Traps & Line 131:<br>• "Government-referred call ends NO_PATIENT — no Rs 500 call-out fee — commands.txt line 71".<br>• Standard government referral copay/share: Government covers 50% of the patient transport fee (base + km), or 100% of call-out fee on NO_PATIENT. | Currently implemented: if `is_no_patient`, `government_share = callout_fee`, `patient_amount = 0.00`; else `government_share = 50% * (base + km)`. | **Compliant.** Matches line 131 trap and standard subsidy rules. |
| **HOSP-01** | **Hospital Bed Reservation & Release** | README Line 52:<br>• "a transported patient takes one bed".<br>• `reasons` includes code `OVERRIDE_BEDS`.<br>• When a patient is being transported, 1 bed of the required specialty is consumed in `hospital_beds`. If a call is cancelled prior to hospital handover, the bed must be released. | `HospitalManager.reserve_bed` decrements bed count upon `TRANSPORTING`. `release_bed` exists. | **Refinement:** Ensure bed is reserved when `TRANSPORTING` begins and released if cancelled while transporting. If no bed is available in any hospital, allow emergency override (`OVERRIDE_BEDS`). |
| **HOSP-02** | **Diversion Boundary at Exactly 5 Minutes (EC-06)** | README EC-06 & Lines 121-122:<br>• Destination hospital goes on DIVERSION exactly 5 minutes before AT_HOSPITAL time: "'more than 5 minutes away' is false, no re-route". | `HospitalManager.evaluate_en_route_diversion`: Re-routes if remaining $> 5$ minutes. If remaining $\le 5$ minutes, returns `should_reroute = False`. | **Compliant.** Mathematically verified against lines 58 & 65. |
| **TRIP-01** | **Trip Statuses & Command Event Names** | README Lines 89-106 & 156-158 (`trip_history.csv`):<br>• `call_id, unit_no, ambulance_id, status, ts`<br>• Exact status names: `DISPATCHED`, `EN_ROUTE`, `ON_SCENE`, `TRANSPORTING`, `AT_HOSPITAL`, `HANDOVER`, `AVAILABLE`, `CANCELLED`, `NO_PATIENT`. | `TripCoordinator` records these exact statuses in `trip_history` log. | **Compliant.** Statuses align directly with command events. |

---

## 2. Summary of Confirmed Code Corrections

1. **`engine/billing.py` (FIN-01):**
   Update `BASE_CHARGES` from $(1000, 2000, 3000)$ to official tariffs:
   - `AmbulanceType.BLS = Decimal("1500.00")`
   - `AmbulanceType.ALS = Decimal("3000.00")`
   - `AmbulanceType.NEONATAL = Decimal("4500.00")`
2. **`engine/hospital.py` (HOSP-01):**
   Add fallback to nearest matching hospital with `OVERRIDE_BEDS` code when all hospitals with the required specialty have 0 beds available. Ensure bed release on cancellation during active transport.
3. **`tests/test_billing.py`:**
   Update test expectations to reflect the corrected official tariffs ($1500, 3000, 4500$).
