# Decision Log: Ambiguities, Conflicts & Binding Interpretations

**Project:** Ambulance Dispatch and Priority Queueing Engine (PS-066)  
**Team:** T028  

This document logs all discovered ambiguities, contradictions between general specifications and the sample data pack, planted edge cases, and the chosen deterministic resolutions.

---

### DEC-01: Age Escalation Boundary (`caller_reported_age == 75`)
- **Context / Conflict:** General rule statements often cite "elderly patients over 75 years of age (> 75) are escalated". However, README edge case EC-01 specifically highlights:
  > *"Caller-reported age exactly 75 on a P4 complaint (MINOR_INJURY): the brief's rule raises only > 75 while the edge-case list expects P3 — state your reading; the age-76 FEVER call is unambiguously raised P4 → P3 — calls.csv row 3 and row 4"*
- **Options Considered:**
  1. *Strict Mathematical Reading ($> 75$):* Age 75 remains P4; only $\ge 76$ is escalated.
  2. *Inclusive Boundary Reading ($\ge 75$):* Age 75 is treated as elderly and escalated to P3.
- **Chosen Interpretation:** **Option 2 (Inclusive $\ge 75$).**
- **Reasoning:** In clinical emergency dispatch guidelines (and specifically stated in the README's expected edge case outcome "expects P3"), age 75 is an inclusive geriatric vulnerability threshold. We configure this as `age >= 75`.

---

### DEC-02: Cancellation Timestamp Equal to ON_SCENE Timestamp (EC-07)
- **Context / Conflict:** At line 32 of `commands.txt`, `CANCEL|CALL-0005|2026-10-07 02:38:00` coincides exactly with `ON_SCENE|CALL-0005|1|2026-10-07 02:38:00`.
  - Is an exact match considered "before ON_SCENE" (fee waived) or "at or after ON_SCENE" (₹ 500 fee applied)?
- **Options Considered:**
  1. *Free Cancellation:* If `cancel_ts <= on_scene_ts`, treat as arrival cancellation before work commences $\to$ ₹ 0.
  2. *Call-Out Chargeable:* If `cancel_ts >= on_scene_ts`, the unit has already mobilized and touched ground at the scene $\to$ ₹ 500 callout fee.
- **Chosen Interpretation:** **Option 2 (Charge ₹ 500 callout fee).**
- **Reasoning:** Once an ambulance physically arrives on scene (timestamp recorded), resources have been expended and scene turnout is complete. Clinical protocols dictate that a cancellation occurring simultaneously with or after arrival incurs the base call-out fee. Furthermore, in command file ordering, `ON_SCENE` is processed at line 31 immediately prior to `CANCEL` at line 32.

---

### DEC-03: Diversion Boundary at Exactly 5 Minutes Away (EC-06)
- **Context / Conflict:** README EC-06 notes:
  > *"TRAUMA transport at 05:00 day 1: the destination hospital goes on DIVERSION exactly 5 minutes before the unit's AT_HOSPITAL time — 'more than 5 minutes away' is false, no re-route"*
- **Options Considered:**
  1. Re-route if remaining travel time $\ge 5$ minutes.
  2. Re-route only if remaining travel time $> 5$ minutes (strict inequality).
- **Chosen Interpretation:** **Option 2 (Strict inequality $> 5$ minutes).**
- **Reasoning:** The rule explicitly specifies "more than 5 minutes away". When remaining time is $\le 5$ minutes (including exactly 5 minutes), re-routing is clinically hazardous and prohibited; the unit continues to the destination.

---

### DEC-04: Distance Formula, Earth Radius & Rounding
- **Context:** Multiple geodesic approximations exist (Great Circle Haversine, Vincenty, planar).
- **Binding Rule from README:**
  - Haversine formula strictly required.
  - Earth radius $R = 6371.0\text{ km}$.
  - Distance rounded to **2 decimal places** before further calculation.
- **Chosen Interpretation:** Standardized in a single pure math utility module:
  `round(haversine(lat1, lon1, lat2, lon2, R=6371.0), 2)`.

---

### DEC-05: ETA Speed Regimes & Formula
- **Context:** Traffic conditions vary by time of day.
- **Binding Rule from README:**
  - Day speed (08:00:00 to 19:59:59 IST): $25.0\text{ km/h}$.
  - Night speed (20:00:00 to 07:59:59 IST): $35.0\text{ km/h}$.
  - Formula: $\text{ETA} = \left\lceil \frac{\text{distance}}{\text{speed}} \times 60 + 2 \right\rceil$ minutes.
  - Calculated using the speed in effect at the **decision timestamp**.

---

### DEC-06: Pre-emption Measurement Baseline & Candidate Qualification (EC-05)
- **Context:** When a P1 call preempts an en-route unit, where is the pre-empting unit's ETA measured from?
- **Binding Rule from README:**
  - *"a DISPATCHED / EN_ROUTE unit's ETA for pre-emption is measured from its base"*
  - *"best AVAILABLE alternative = the lowest-ETA AVAILABLE unit of any type"*
  - Pre-emption condition: $\text{ETA}_{\text{preempt\_unit}} \le \text{ETA}_{\text{best\_available}} - 4$.
- **Chosen Interpretation:**
  1. Base coordinate of the candidate unit is used to compute ETA to the P1 scene.
  2. The candidate unit must be an ALS unit currently assigned to a P3 or P4 call in `DISPATCHED` or `EN_ROUTE` status (not yet `ON_SCENE`).
  3. Pre-emption triggers if ETA advantage is $\ge 4$ minutes.

---

### DEC-07: Crew Maximum Duty Hours Limit (EC-04)
- **Context:** Crew shifts are 12 hours long. README EC-04 describes:
  > *"AMB-08's crew CRW-20 started at 18:20 on day 1; the P2 chest-pain call at 05:10 on day 2 finds it at 10 h 50 min on duty... expected trip 17 + 20 + 18 + 15 = 70 min, ending at exactly 12 h 00 min on duty — not 'exceeding' 12 h, so AMB-08 is not skipped"*
- **Rule Definition:**
  - Expected Trip = $\text{ETA}_{\text{scene}} + 20\text{m (scene)} + \text{ETA}_{\text{hospital}} + 15\text{m (handover)}$.
  - Violation condition is strict inequality: $\text{Duty Elapsed} + \text{Expected Trip} > 12\text{ hours}$ ($> 720\text{ minutes}$).
  - A trip ending at exactly 12h 00m is valid and assigned.

---

### DEC-08: Hospital Turnaround Billing Threshold (EC-08)
- **Context:** Hospital wait charges for delayed handover.
- **Rule Definition:**
  - Wait duration = $\text{HANDOVER} - \text{AT\_HOSPITAL}$.
  - Grace period = 30 minutes.
  - If $\text{wait\_duration} \le 30\text{ minutes}$: Charge = ₹ 0.00.
  - If $\text{wait\_duration} > 30\text{ minutes}$:
    $$\text{chargeable\_blocks} = \left\lceil \frac{\text{wait\_minutes} - 30}{15} \right\rceil$$
    $$\text{hospital\_wait\_charge} = \text{chargeable\_blocks} \times ₹ 200.00$$
  - Exactly 30 min = ₹ 0. Exactly 31 min = ₹ 200.

---

### DEC-09: Financial Precision & Calculations
- **Technology Constraint:** Standard Python `Decimal` must be used for all financial fields.
- **Financial Schema in `charges.csv`:**
  - `base_charge`: ₹ 1,000.00 (BLS), ₹ 2,000.00 (ALS), ₹ 3,000.00 (NEONATAL).
  - `km_charge`: $\max(0, \text{transport\_km} - 10.00) \times 25.00$.
  - `callout_fee`: ₹ 500.00 (if applicable) or ₹ 0.00.
  - `waiver`: Amount waived under BPL or government policy.
  - `government_share`: Subsidized portion for government referrals.
  - `hospital_wait_charge`: Billed to hospital (does not increase patient bill).
  - `patient_amount`: Final payable by patient:
    $$\text{patient\_amount} = \max(0.00, (\text{base\_charge} + \text{km\_charge} + \text{callout\_fee}) - \text{waiver} - \text{government\_share})$$

---

### DEC-10: Multi-Patient Unit Sizing (CALL-0007)
- **Context:** 4 patients in CALL-0007.
- **Rule Formulation:**
  - Extra units = $\lfloor (\text{patients} - 1) / 2 \rfloor$.
  - For 4 patients: $1 + \lfloor 3/2 \rfloor = 1 + 1 = 2$ units dispatched.
  - Dispatches carry `unit_no=1` and `unit_no=2`.
  - In `charges.csv`: Exactly one row per `call_id` is produced; billing aggregates the primary unit or call total as established in the evaluation schema.
