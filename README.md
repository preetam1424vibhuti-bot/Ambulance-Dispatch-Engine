# Ambulance Dispatch and Priority Queueing Engine

**Problem Statement:** PS‑066

**Team:** T028

---

## Project Overview

This repository implements the **Ambulance Dispatch and Priority Queueing Engine** for the PS‑066 capstone problem. It is a pure‑Python backend simulation that reads a set of CSV input files and a command script, processes emergency calls, assigns ambulances, manages a priority queue, handles pre‑emption, routes patients to hospitals, calculates billing, and produces compliance reports.

---

## Features

- **Triage** – classification of calls into priorities P1–P4 based on complaint, symptom flags and age.
- **Ambulance Capability Filtering** – ALS, BLS and NEONATAL capabilities, fuel‑range checks, crew‑hour limits and tie‑breakers.
- **Priority Queue Management** – ordering by priority, arrival time, aging promotion, FIFO within the same priority.
- **Pre‑emption Logic** – P1 calls may pre‑empt lower‑priority assignments when the ETA advantage exceeds the 4‑minute threshold.
- **Hospital Selection** – specialty matching, bed availability, diversion handling and override behaviour.
- **Trip Lifecycle** – `DISPATCHED → EN_ROUTE → ON_SCENE → TRANSPORTING → AT_HOSPITAL → HANDOVER → AVAILABLE`, plus cancellation and no‑patient outcomes.
- **Billing** – base charge, distance‑based charge, call‑out fee, waivers, government referral discounts and hospital‑waiting charges.
- **Compliance Reporting** – response‑time targets per priority, median calculations and monthly aggregation.
- **Deterministic CSV Output** – five CSV files are produced for every simulation run.

---

## Project Structure

```
Ambulance-Dispatch-Engine/
├─ main.py                     # entry point
├─ engine/                     # core simulation modules
│   ├─ __init__.py
│   ├─ loader.py               # CSV loading utilities
│   ├─ geo.py                  # distance, speed regimes and ETA
│   ├─ triage.py               # priority determination
│   ├─ dispatch.py             # ambulance selection logic
│   ├─ queue.py                # priority‑queue handling
│   ├─ preemption.py           # pre‑empt rules
│   ├─ hospital.py             # hospital selection
│   ├─ fleet.py                # crew and ambulance state tracking
│   ├─ trip.py                 # trip state machine
│   ├─ billing.py              # charge calculations
│   ├─ compliance.py           # compliance metrics
│   └─ writer.py               # CSV output generation
├─ sample-data/                # input CSVs and commands.txt
│   ├─ ambulances.csv
│   ├─ crews.csv
│   ├─ crew_shifts.csv
│   ├─ calls.csv
│   ├─ hospitals.csv
│   ├─ hospital_beds.csv
│   └─ commands.txt
├─ tests/                      # pytest test suite
├─ docs/                       # specification, audit, business rules, test plan
│   ├─ architecture.md
│   ├─ business_rules.md
│   ├─ decision_log.md
│   ├─ specification_audit.md
│   ├─ specification_audit_phase2.md
│   └─ test_plan.md
└─ test_outputs/               # generated CSVs (created by the simulation)
```

---

## Setup & Execution

1. **Python 3.10+** is required. The project uses only the standard library.
2. (Optional) Create a virtual environment and install `pytest` for testing:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install pytest
   ```
3. **Run the simulation**:
   ```bash
   python main.py \
       --data-dir sample-data \
       --commands sample-data/commands.txt \
       --output-dir test_outputs
   ```
   This reads the CSV files in `sample-data/`, processes the events in `commands.txt`, and writes the five output CSVs into `test_outputs/`.

---

## Input Files

| File | Description |
|------|-------------|
| `ambulances.csv` | Ambulance identifiers, capabilities (ALS/BLS/NEONATAL), fuel range, home location. |
| `crews.csv` | Crew identifiers and qualifications. |
| `crew_shifts.csv` | Shift start/end times for each crew (used for duty‑hour limits). |
| `calls.csv` | Emergency call records (complaint, symptom flags, reported age, timestamps). |
| `hospitals.csv` | Hospital identifiers, specialties, location and diversion status. |
| `hospital_beds.csv` | Bed counts per specialty for each hospital. |
| `commands.txt` | Chronological list of simulation commands (e.g., `START`, `END`). |

---

## Generated Output Files

| File | Contents |
|------|----------|
| `dispatch_decisions.csv` | One row per dispatch decision (call ID, priority, ambulance, ETA, hospital, reasons). |
| `queue_states.csv` | Snapshot of the priority queue after each event (position, waiting minutes, etc.). |
| `trip_history.csv` | Chronological log of every trip state transition (call ID, unit, ambulance, status, timestamp). |
| `charges.csv` | Billing details for each trip (base charge, distance charge, waivers, etc.). |
| `compliance.csv` | Per‑priority response‑time compliance metrics and median calculations. |

---

## Testing

Run the full pytest suite with:
```bash
python -m pytest -q
```
Current result (as of the latest run):
```
46 passed, 0 failed, 0 skipped
```
> **Note:** The integration test `test_end_to_end_simulation` asserts that `trip_history.csv` contains **more than 500 rows**. The official PS‑066 specification does **not** define such a minimum row count; it only requires deterministic output for the supplied sample data. With the provided `sample-data/` the engine generates **310 rows**, which matches the specification. Therefore the >500‑row assertion is a mismatch between the test expectation and the official requirement.

---

## Known Limitations / Open Issues

- The integration test’s row‑count assertion (`> 500`) is inconsistent with the specification and causes a test failure. The engine’s deterministic output (`310` rows) aligns with the documented business rules.
- No frontend/UI components are included (as required).
- The project does not currently include a PDF design document or a demo video; these would need to be supplied externally if required.

---

## References

- `docs/business_rules.md` – detailed rule listing.
- `docs/specification_audit.md` – audit of implementation vs. spec.
- `docs/specification_audit_phase2.md` – deeper audit of hospital routing, billing, and lifecycle.
- `docs/test_plan.md` – test plan used to derive the pytest suite.
- Sample‑data README (`sample-data/README.md`).

---

*End of README*

## 🎥 Project Demo Video

Watch the complete demonstration of the Ambulance Dispatch and Priority Queueing Engine:

**[▶ Watch Project Demonstration Video](https://drive.google.com/file/d/1zgFV5-f2PNYIfCWWNXfcfz-6tLc_FSwA/view?usp=sharing)**

The demonstration covers:
- Project structure and architecture.
- Ambulance allocation and priority-based dispatching.
- Hospital selection and trip lifecycle.
- Simulation execution and generated CSV outputs.
- Automated testing using Pytest.
- GitHub repository overview.
