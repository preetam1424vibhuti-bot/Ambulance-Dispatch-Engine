# Business Rules Specification (PS-066)

**Project:** Ambulance Dispatch and Priority Queueing Engine  
**Domain:** Healthcare – Emergency Services  
**Team:** T028  

This document details all business rules governing the dispatch engine. Each rule is uniquely identified (BR-01 to BR-25), testable, and deterministic.

---

### Triage and Priority Assignment

#### **BR-01: Baseline Priority Classification by Complaint**
Every incoming call is classified into a baseline clinical priority based strictly on `complaint_category`:
- **P1 (Critical / Life-Threatening):** `CARDIAC_ARREST`, `UNRESPONSIVE`, `MAJOR_TRAUMA`.
- **P2 (Emergency / Severe):** `CHEST_PAIN`, `STROKE_SYMPTOMS`, `SEVERE_BLEEDING`, `OBSTETRIC_EMERGENCY`, `NEONATAL_DISTRESS`.
- **P3 (Urgent):** `BREATHING_DIFFICULTY` (without cyanosis), `FRACTURE`, `MODERATE_PAIN`, `FEVER_WITH_RISK`.
- **P4 (Non-Urgent):** `MINOR_INJURY`, `FEVER`, `OTHER`.

#### **BR-02: Symptom-Based Priority Escalation**
If a call has `complaint_category` equal to `BREATHING_DIFFICULTY` and `symptom_flags` contains `CYANOSIS`, its priority is escalated from baseline **P3 to P1**.

#### **BR-03: Age-Based Vulnerability Escalation**
If `caller_reported_age` is present and valid:
- If `age > 75` (or `age >= 75` as clarified in EC-01 / Decision Log): Any call triaged at **P4** is escalated to **P3**.
- If `age < 1` (infant/neonate, reported as `0`): Any call triaged at **P4** is escalated to **P3**.
- Calls already at P1, P2, or P3 are not changed by age escalation. If age is missing (empty), no escalation occurs.

---

### Ambulance Capability & Required Resources

#### **BR-04: Capability Matching Matrix**
Calls require specific ambulance clinical configurations:
- **ALS (Advanced Life Support):** Required for all **P1** and **P2** calls (except `NEONATAL_DISTRESS`).
- **NEONATAL:** Required for `NEONATAL_DISTRESS` calls.
- **BLS (Basic Life Support):** Required for **P3** and **P4** calls.
- **Cross-Capability Rule:** An **ALS** unit may serve P3 or P4 calls if no BLS unit is available and no higher-priority call is queued/pending. A **BLS** unit *cannot* be dispatched to P1 or P2 calls unless explicitly permitted as a secondary/downgraded unit. A **NEONATAL** unit is strictly dedicated to `NEONATAL_DISTRESS` and obstetric transfers when specified.

#### **BR-05: Multi-Patient Escalation (Second-Unit Dispatch)**
For Mass Casualty / Multi-Injury Incidents where `patients > 1`:
- 1 patient $\rightarrow$ 1 unit.
- For each additional 2 patients beyond the first, 1 additional ambulance is dispatched.
  $$\text{Units Required} = 1 + \left\lfloor \frac{\text{patients} - 1}{2} \right\rfloor$$
  *(e.g., 1 patient = 1 unit; 2–3 patients = 2 units; 4–5 patients = 3 units).*
- In sample data (CALL-0007 with 4 patients), exactly 2 units are dispatched (labeled `unit_no=1` and `unit_no=2`).

---

### Priority Queueing & Ordering

#### **BR-06: Multi-Tier Strict Priority Queue**
Calls that cannot be immediately dispatched enter a priority queue ordered strictly by:
1. **Clinical Priority:** $P1 > P2 > P3 > P4$.
2. **Waiting Time (FIFO within priority):** Earlier `call_ts` precedes later `call_ts`.
3. **Tie-Breaker:** Lower lexicographical `call_id` (e.g., `CALL-0001` before `CALL-0002`).

#### **BR-07: Queue Pre-emption and Re-insertion**
When a pre-empted unit is reassigned to a higher-priority call (see BR-13), the displaced call is immediately returned to the queue at the head of its priority class, retaining its original `call_ts`.

---

### Fleet Availability & Distance Calculations

#### **BR-08: Geodesic Distance Formula**
All distances between coordinates $(\text{lat}_1, \text{lon}_1)$ and $(\text{lat}_2, \text{lon}_2)$ must use the Great-Circle Haversine formula with mean Earth radius $R = 6371.0\text{ km}$, rounded to 2 decimal places:
$$d = 2 R \arcsin \left( \sqrt{\sin^2\left(\frac{\Delta \phi}{2}\right) + \cos \phi_1 \cos \phi_2 \sin^2\left(\frac{\Delta \lambda}{2}\right)} \right)$$

#### **BR-09: Speed Regimes and ETA Calculation**
Travel speed depends deterministically on the time of dispatch:
- **Daytime (08:00:00 to 19:59:59 IST):** Speed $v_{\text{day}} = 25.0\text{ km/h}$.
- **Nighttime (20:00:00 to 07:59:59 IST):** Speed $v_{\text{night}} = 35.0\text{ km/h}$.
- **Turnout / Mobilization Buffer:** $t_{\text{buffer}} = 2\text{ minutes}$.
- **Formula:**
  $$\text{ETA (minutes)} = \left\lceil \frac{d}{v} \times 60 + 2 \right\rceil$$

---

### Unit Selection & Operational Feasibility

#### **BR-10: Fuel Range Feasibility Filter**
Before an ambulance can be considered for dispatch to a scene at distance $d_{\text{base}\to\text{scene}}$:
$$\text{fuel\_range\_km} \ge (2 \times d_{\text{base}\to\text{scene}}) + 10.00\text{ km}$$
If $\text{fuel\_range\_km} < (2 \times d_{\text{base}\to\text{scene}}) + 10.00$, the unit is skipped with reason `FUEL_SKIP`. If fuel range is exactly equal to $(2 \times d) + 10$, it is eligible.

#### **BR-11: Crew Shift and Maximum Duty Hours**
Ambulances must be currently staffed by an active crew (`crew_shifts.csv` covering current timestamp).
- **Shift Eligibility:** Current timestamp must fall within `[shift_start_ts, shift_end_ts)`.
- **Duty Duration Limit:** A dispatch must not cause crew cumulative shift time to exceed **12 hours (720 minutes)** upon expected trip completion:
  $$\text{Shift Elapsed Time} + \text{Expected Trip Duration} \le 12\text{ hours}$$
  $$\text{Expected Trip Duration} = \text{ETA}_{\text{scene}} + \text{Scene Time (20m)} + \text{ETA}_{\text{hospital}} + \text{Handover Time (15m)}$$
- If expected end exceeds 12h, the unit is skipped with reason `CREW_SKIP`. Exactly 12 hours is permitted.

#### **BR-12: Ambulance Selection Tie-Breaking Cascade**
Among all available, capable, fuel-eligible, and crew-eligible units:
1. **Lowest ETA** to the scene.
2. **Longest Idle Time (AVAILABLE-since):** Earlier timestamp when the unit became `AVAILABLE`.
3. **Lexicographical `ambulance_id`:** e.g., `AMB-04` before `AMB-05`.

---

### Pre-emption & Hospital Selection

#### **BR-13: Pre-emption Rule for P1 Calls**
If a **P1** call arrives and no eligible ALS unit is `AVAILABLE`:
- Active units currently in `DISPATCHED` or `EN_ROUTE` status assigned to **P3** or **P4** calls may be evaluated for pre-emption.
- Pre-emption condition: The pre-empted unit's ETA from its base to the P1 scene must be **at least 4 minutes faster** than the best available alternative unit:
  $$\text{ETA}_{\text{preempt}} \le \text{ETA}_{\text{best\_available}} - 4$$
- The pre-empted unit is reassigned to the P1 call (`reason: PREEMPT`), and the displaced call returns to the head of its priority queue.

#### **BR-14: Hospital Selection & Bed Availability**
Patients requiring transport are routed to the nearest appropriate hospital:
1. Hospital must support the specialty dictated by the complaint:
   - `CARDIAC_ARREST`, `CHEST_PAIN` $\rightarrow$ `CARDIAC`
   - `STROKE_SYMPTOMS` $\rightarrow$ `STROKE`
   - `MAJOR_TRAUMA`, `SEVERE_BLEEDING`, `FRACTURE` $\rightarrow$ `TRAUMA`
   - `OBSTETRIC_EMERGENCY` $\rightarrow$ `OBSTETRIC`
   - `NEONATAL_DISTRESS` $\rightarrow$ `NEONATAL`
   - All others $\rightarrow$ `GENERAL`
2. Hospital must **not** be on `DIVERSION`.
3. Hospital must have `beds_available > 0` for that specialty.
4. Nearest eligible hospital by Haversine distance from the scene.
5. Bed consumption: When a unit departs scene (`TRANSPORTING`), 1 bed is reserved/consumed in `hospital_beds`.

#### **BR-15: Hospital Diversion Handling**
- If a hospital declares `DIVERSION|hospital_id|ts|ON`, no new transports may be assigned to it.
- **Active En-Route Diversion:** If a unit is `TRANSPORTING` towards a hospital that goes on diversion:
  - If the ambulance is **more than 5 minutes away** from arrival, it must be re-routed to the next nearest eligible hospital.
  - If the ambulance is **5 minutes or less away** ($\le 5\text{ min}$), it proceeds to the original hospital without re-routing.

---

### Lifecycle Events & Statuses

#### **BR-16: Deterministic Trip State Machine**
Each dispatched unit moves strictly through:
$$\text{DISPATCHED} \to \text{EN\_ROUTE} \to \text{ON\_SCENE} \to [\text{TRANSPORTING} \to \text{AT\_HOSPITAL} \to \text{HANDOVER}] \to \text{AVAILABLE}$$
- Non-transport paths:
  - Caller cancellation: $\to \text{AVAILABLE}$
  - No patient found: $\to \text{AVAILABLE}$

#### **BR-17: Cancellation Handling**
- If a `CANCEL` event arrives before `ON_SCENE`, the dispatch is aborted immediately; the ambulance becomes `AVAILABLE` (returns to base).
- If `CANCEL` arrives at or after `ON_SCENE`, the call-out fee applies.

#### **BR-18: No-Patient Outcome**
If crew arrives on scene and issues `NO_PATIENT`:
- The unit transitions directly to `AVAILABLE`.
- Standard call-out fee applies (subject to government waiver rules).

---

### Billing & Financial Calculations (Decimal Arithmetic)

#### **BR-19: Base Transport Tariffs**
Standard fees for transported calls:
- **ALS Base Charge:** ₹ 2,000.00
- **BLS Base Charge:** ₹ 1,000.00
- **NEONATAL Base Charge:** ₹ 3,000.00
- **Distance Charge:**
  - First 10 km: Included in base charge.
  - Above 10 km: ₹ 25.00 per km (calculated on rounded Haversine transport distance).
    $$\text{km\_charge} = \max(0.00, \text{transport\_km} - 10.00) \times 25.00$$

#### **BR-20: Call-Out Fee**
- If an ambulance is dispatched and reaches scene (`ON_SCENE`), but the trip ends in `NO_PATIENT` or cancellation at/after `ON_SCENE`:
  $$\text{callout\_fee} = ₹\ 500.00$$
- If cancelled prior to `ON_SCENE`: ₹ 0.00.

#### **BR-21: Hospital Turnaround / Waiting Charges**
- Free turnaround window: **30 minutes** from `AT_HOSPITAL` to `HANDOVER`.
- Delays exceeding 30 minutes are billed to the receiving hospital at ₹ 200.00 per 15-minute block (or part thereof):
  $$\text{excess\_minutes} = \max(0, \text{wait\_minutes} - 30)$$
  $$\text{hospital\_wait\_charge} = \left\lceil \frac{\text{excess\_minutes}}{15} \right\rceil \times 200.00$$

#### **BR-22: Subsidies, Waivers, and Government Sharing**
- **BPL (Below Poverty Line) Waiver:** If `bpl == true`, 100% of patient charges (`base_charge`, `km_charge`, `callout_fee`) are waived (`waiver = total_charge`, `patient_amount = 0.00`).
- **Government-Referred Calls:** If `government_referred == true`:
  - Government covers 50% of the patient transport fee (or 100% of call-out fee if applicable).
  - For `NO_PATIENT`, government-referred call-out fee of ₹ 500 is covered / waived (`patient_amount = 0.00`).

---

### Compliance & Quality KPIs

#### **BR-23: Target Response Time Thresholds**
Response time is defined as:
$$\text{Response Time} = \text{ON\_SCENE ts} - \text{call\_ts}$$
Target compliance thresholds by priority:
- **P1:** $\le 8\text{ minutes}$ (480 seconds)
- **P2:** $\le 15\text{ minutes}$ (900 seconds)
- **P3:** $\le 30\text{ minutes}$ (1800 seconds)
- **P4:** $\le 60\text{ minutes}$ (3600 seconds)

#### **BR-24: Compliance Metrics Aggregation**
When `PRINT_COMPLIANCE|date` is processed:
- Group all calls whose `call_ts` falls on that date by clinical priority.
- For multi-unit calls, response time is measured to the arrival of the **first unit** on scene.
- Calculate:
  - Total calls per priority.
  - Compliant calls ($\text{Response Time} \le \text{Threshold}$).
  - Compliance Percentage: $\frac{\text{compliant}}{\text{total}} \times 100$, rounded to 1 or 2 decimal places.
  - Median Response Time in minutes (using standard statistical definition).

#### **BR-25: Deterministic Evaluation & Audit Log**
All event executions, queue snapshots, dispatch decisions, and compliance summaries must follow the exact CSV output schemas specified in the sample data pack reference (`dispatch_decisions.csv`, `queue_states.csv`, `trip_history.csv`, `charges.csv`, `compliance.csv`).
