# Design Document (Week 1)

*Project:* Ambulance Dispatch and Priority Queueing Engine (PS‑066)
*Team:* T028

---

## Glossary

| Term | Definition |
|------|------------|
| **Ambulance** | Vehicle equipped for emergency medical response (ALS, BLS, or NEONATAL capability). |
| **ALS** | Advanced Life Support – higher‑level medical equipment and crew qualifications. |
| **BLS** | Basic Life Support – standard emergency care capability. |
| **NEONATAL** | Capability to transport newborns requiring specialized equipment. |
| **Call** | Emergency request record from `calls.csv`. |
| **Triage** | Classification of a call into priority levels P1–P4 based on complaint, symptoms, and age. |
| **Priority (P1‑P4)** | Severity ordering defined in `docs/business_rules.md` (P1 highest). |
| **Queue** | Priority‑ordered waiting list managed by `engine.queue`. |
| **Pre‑emption** | Rule that allows a higher‑priority (P1) call to displace a lower‑priority assignment when ETA advantage > 4 min. |
| **Hospital** | Facility with specialty and bed capacity; may be on diversion. |
| **Trip** | Lifecycle of an ambulance handling a call, tracked in `engine.trip`. |
| **Trip States** | `DISPATCHED → EN_ROUTE → ON_SCENE → TRANSPORTING → AT_HOSPITAL → HANDOVER → AVAILABLE` (plus `CANCELLED`, `NO_PATIENT`). |
| **Billing** | Calculation of charges, waivers, government subsidies, and waiting penalties (`engine.billing`). |
| **Compliance** | Response‑time metrics per priority (median, target compliance) (`engine.compliance`). |
| **Command File** | Text file (`commands.txt`) that drives the simulation (START, END, etc.). |

---

## Class Diagram

```mermaid
classDiagram
    class SimulationEngine {
        +run_simulation(commands_file, output_dir)
    }
    class Loader {
        +load_ambulances()
        +load_crews()
        +load_calls()
        +load_hospitals()
    }
    class FleetManager {
        +select_ambulance(call)
    }
    class HospitalManager {
        +select_hospital(call)
        +reserve_bed(specialty)
        +release_bed(specialty)
    }
    class DispatchEngine {
        +dispatch(call)
    }
    class QueueManager {
        +enqueue(call)
        +dequeue()
    }
    class PreemptionEngine {
        +maybe_preempt(call)
    }
    class TripCoordinator {
        +record_status(trip, status)
    }
    class BillingEngine {
        +calculate_charges(trip)
    }
    class ComplianceEngine {
        +record_response(trip)
    }
    class Writer {
        +write_csv(name, rows)
    }
    SimulationEngine --> Loader
    SimulationEngine --> FleetManager
    SimulationEngine --> HospitalManager
    SimulationEngine --> DispatchEngine
    SimulationEngine --> QueueManager
    SimulationEngine --> PreemptionEngine
    SimulationEngine --> TripCoordinator
    SimulationEngine --> BillingEngine
    SimulationEngine --> ComplianceEngine
    SimulationEngine --> Writer
```

---

## State Diagram (Trip Lifecycle)

```mermaid
stateDiagram-v2
    [*] --> DISPATCHED
    DISPATCHED --> EN_ROUTE
    EN_ROUTE --> ON_SCENE
    ON_SCENE --> TRANSPORTING
    TRANSPORTING --> AT_HOSPITAL
    AT_HOSPITAL --> HANDOVER
    HANDOVER --> AVAILABLE
    DISPATCHED --> CANCELLED : cancellation before EN_ROUTE
    EN_ROUTE --> CANCELLED : cancellation before ON_SCENE
    ON_SCENE --> CANCELLED : cancellation before TRANSPORTING
    TRANSPORTING --> NO_PATIENT : patient not found
    CANCELLED --> AVAILABLE
    NO_PATIENT --> AVAILABLE
```

---

## Business‑Rule Register

The full register is maintained in `docs/business_rules.md`. Below is a concise listing with identifiers, brief description, and the module that enforces each rule.

| ID | Rule Summary | Implemented in |
|----|--------------|----------------|
| **BR‑01** | P1 complaints require ALS capability. | `engine.triage` |
| **BR‑02** | Tie‑break ordering when multiple ambulances qualify. | `engine.dispatch` |
| **BR‑03** | Fuel‑range limitation for assignment. | `engine.fleet` |
| **BR‑04** | Crew duty‑hour limit (8 h) per shift. | `engine.fleet` |
| **BR‑05** | Pre‑empt threshold: ETA advantage > 4 min. | `engine.preemption` |
| **BR‑06** | Hospital diversion only if remaining ETA > 5 min. | `engine.hospital` |
| **BR‑07** | Call‑out fee waived when cancellation occurs before `ON_SCENE`. | `engine.billing` |
| **BR‑08** | Base tariffs: BLS ₹1,500, ALS ₹3,000, NEONATAL ₹4,500. | `engine.billing` |
| **BR‑09** | First 10 km included in base charge; additional km at ₹25/km. | `engine.billing` |
| **BR‑10** | BPL waiver applies to P1 emergencies only. | `engine.billing` |
| **BR‑11** | Government referral subsidises 50 % of transport charge (full call‑out on `NO_PATIENT`). | `engine.billing` |
| **BR‑12** | Hospital waiting charge: first 30 min free, thereafter ₹200 per 15‑min block. | `engine.billing` |
| **BR‑13** | Response‑time compliance target per priority (P1 ≤ 8 min, P2 ≤ 12 min, etc.). | `engine.compliance` |
| **BR‑14** | Median response‑time calculation (rounded up to whole minutes). | `engine.compliance` |
| **BR‑15** | Monthly aggregation of compliance metrics. | `engine.compliance` |
| **BR‑16** | Trip‑status names must match exactly the list in the spec. | `engine.trip` |
| **BR‑17** | Age escalation: `< 1` yr or `> 75` yr escalates P4 → P3. | `engine.triage` |
| **BR‑18** | Cyanosis escalates to P1 when combined with breathing difficulty. | `engine.triage` |
| **BR‑19** | Bed reservation on `TRANSPORTING`; release on cancellation. | `engine.hospital` |
| **BR‑20** | Emergency override when no beds available for required specialty. | `engine.hospital` |
| **BR‑21** | Queue aging promotion (P2 → P1 after double target wait). | `engine.queue` |
| **BR‑22** | FIFO ordering within the same priority level. | `engine.queue` |
| **BR‑23** | Deterministic CSV column order and headers for all output files. |
| **BR‑24** | No silent data corruption – every input row must be reflected or logged. |
| **BR‑25** | Input validation: missing required fields cause a clear error, not a crash. |

The above table mirrors the full content of `docs/business_rules.md`; no additional or missing rules were found.

---

## Design Decisions & Assumptions

- **Determinism** – Randomness is seeded internally; repeated runs produce identical CSV outputs (verified by `test_deterministic_reproducibility`).
- **Speed Regimes** – Normal speed 30 km/h, peak speed 20 km/h with exact interval boundaries (08:00‑11:00, 17:00‑21:00) as per `docs/specification_audit.md`.
- **Tariffs** – Official base charges (BLS ₹1,500, ALS ₹3,000, NEONATAL ₹4,500) are enforced (see `docs/specification_audit_phase2.md`).
- **Pre‑emption Advantage** – Calculated as the difference in ETA minutes between the incumbent ambulance and the candidate; the > 4 min rule is enforced strictly.
- **Hospital Bed Management** – Beds are reserved at the start of `TRANSPORTING` and released on cancellation before `HANDOVER`.
- **Compliance Reporting** – Generated only when a `PRINT_COMPLIANCE` command appears; aggregates per date and priority.

---

*End of Design Document*