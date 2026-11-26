# System Architecture Specification (PS-066)

**Project:** Ambulance Dispatch and Priority Queueing Engine  
**Domain:** Healthcare – Emergency Services  
**Team:** T028  

---

## 1. Architectural Philosophy & Design Principles

The engine is engineered as a **deterministic, discrete-event simulation and dispatch state machine**. It strictly adheres to:
1. **Zero External Dependencies / Standard Library First:** Built on native Python 3.10+ (dataclasses, typing, collections, decimal, math, csv). Only `pytest` is used for test execution.
2. **Pure Determinism:** Given the same initial CSV states and sequence of commands, the system produces the exact byte-for-byte identical CSV output files every execution.
3. **Decoupled Domain Layers:** Distinct separation between file ingestion, domain entities, geo/ETA computation, clinical triage, dispatch policy, queue management, billing, compliance aggregation, and output serialization.
4. **No Premature Storage Overhead:** No database engines or web frameworks. In-memory indexing using efficient native structures (`heapq`, `dict`, `list`, `dataclass`) provides sub-millisecond execution over hundreds of commands.

---

## 2. High-Level System Architecture

```
                          +-------------------------+
                          |      Command File       |
                          |     (commands.txt)      |
                          +------------+------------+
                                       |
                                       v
                          +-------------------------+
                          |    Command Dispatcher   |
                          |     & Event Engine      |
                          +------------+------------+
                                       |
       +-------------------------------+-------------------------------+
       |                               |                               |
       v                               v                               v
+--------------+               +---------------+               +---------------+
| Static / CSV |               | PriorityQueue |               | Fleet & Trip  |
| Data Loader  |               |  (P1 > P2 >   |               | State Machine |
| (Ambulance,  |               |   P3 > P4)    |               | (Lifecycle)   |
| Crew, Hosp)  |               +-------+-------+               +-------+-------+
+-------+------+                       |                               |
        |                              |                               |
        +------------------------------+-------------------------------+
                                       |
                                       v
                          +-------------------------+
                          | Dispatch Engine & Policy|
                          | - Triage (BR-01..03)    |
                          | - Distance/ETA (BR-08)  |
                          | - Fuel/Duty (BR-10..11) |
                          | - Selection & Tie-break |
                          | - Pre-emption (BR-13)   |
                          | - Hospital & Beds       |
                          +------------+------------+
                                       |
       +-------------------------------+-------------------------------+
       |                               |                               |
       v                               v                               v
+--------------+               +---------------+               +---------------+
|   Billing    |               |  Compliance   |               | Output Serial-|
|  Calculator  |               |  Aggregator   |               |  izer to CSV  |
| (Decimal BR) |               |  (KPIs & Med) |               | (5 CSV files) |
+--------------+               +---------------+               +---------------+
```

---

## 3. Core Modules & Responsibilities

| Module | Responsibility |
|---|---|
| `engine.models` | Immutable dataclasses representing `Ambulance`, `Crew`, `CrewShift`, `Hospital`, `HospitalBed`, `Call`, `TripState`, and `DispatchDecision`. |
| `engine.loader` | Parses initial CSV files (`ambulances.csv`, `crews.csv`, `crew_shifts.csv`, `hospitals.csv`, `hospital_beds.csv`, `calls.csv`). Validates types, non-null constraints, and indexes entities by ID. |
| `engine.geo` | Computes Haversine distances with Earth radius $R=6371.0\text{ km}$ (2 decimal places) and calculates deterministic ETAs using day/night speed limits ($25\text{ km/h}$ / $35\text{ km/h}$) and 2-minute turnout buffer. |
| `engine.triage` | Implements BR-01, BR-02, BR-03 to map complaints, symptom flags (cyanosis), and age vulnerabilities into clinical priorities ($P1 \dots P4$) and identifies hospital specialty requirements. |
| `engine.queue` | Deterministic priority queue ordered by $(priority, call\_ts, call\_id)$ managing queued and pre-empted calls. |
| `engine.fleet` | Tracks dynamic state of ambulances (`AVAILABLE`, `DISPATCHED`, `EN_ROUTE`, `ON_SCENE`, `TRANSPORTING`, `AT_HOSPITAL`, `HANDOVER`), location, available-since timestamps, and fuel limits. |
| `engine.dispatch` | Implements ambulance selection cascade: capability match, fuel feasibility, 12-hour crew shift limit, nearest ETA, longest idle tie-breaker, lexical ID tie-breaker, and pre-emption logic. Also coordinates hospital routing and bed reservation. |
| `engine.trip` | Lifecycle coordinator driving state transitions from command events (`EN_ROUTE`, `ON_SCENE`, `TRANSPORTING`, `AT_HOSPITAL`, `HANDOVER`, `AVAILABLE`, `CANCEL`, `NO_PATIENT`, `DIVERSION`). |
| `engine.billing` | Financial calculation engine using `Decimal` for base tariffs, km charges, call-out fees, hospital turnaround waiting fees, BPL waivers, and government share deductions. |
| `engine.compliance` | Tracks response times ($\text{ON\_SCENE} - \text{call\_ts}$), evaluates compliance against P1..P4 target thresholds, and computes median response times. |
| `engine.dispatcher` | Reads `commands.txt` line by line, invokes corresponding handlers, records output rows, and triggers queue evaluations. |
| `engine.writer` | Serializes simulation results into the 5 mandatory CSV output files with exact headers and formatting conventions. |

---

## 4. Domain Representation & Data Structures

### Fleet & Unit State
- Represented as `Ambulance` entities with mutable dynamic state:
  - `status`: Enum (`AVAILABLE`, `DISPATCHED`, `EN_ROUTE`, `ON_SCENE`, `TRANSPORTING`, `AT_HOSPITAL`, `HANDOVER`).
  - `current_lat`, `current_lon`: Coordinates (when `AVAILABLE`, strictly at base).
  - `available_since`: Timestamp when the unit last became `AVAILABLE`.
  - `active_trip`: Pointer to current trip(s) assigned.
- **Lookup:** Dict mapping `ambulance_id -> Ambulance` for $O(1)$ updates.

### Calls & Triaging
- Loaded into memory as a lookup table `call_id -> Call`.
- Triage outputs an augmented object containing `priority: int`, `specialty_needed: str`, `units_needed: int`.

### Priority Queue
- Implemented as a binary min-heap (`heapq`) paired with an entry lookup dictionary for $O(1)$ pre-emption removal or priority updates.
- Heap sort key tuple: `(priority_int, call_ts, call_id)`.
  - Ties in arrival are broken deterministically by `call_id`.

### Hospital Beds & Specialties
- Tracked per hospital and specialty:
  `dict[tuple[hospital_id, specialty], int]`.
- Fast lookup for eligible hospitals matching required specialty, non-diverted status, and positive bed availability.

---

## 5. Command Processing & Event Flow

Commands from `commands.txt` are executed strictly in sequential order:

1. **`CALL|call_id|ts`**:
   - Look up call record from `calls.csv`.
   - Perform triage (BR-01..03) and determine units needed (BR-05).
   - Attempt immediate dispatch. If an eligible unit is found:
     - Assign unit, select destination hospital, record decision in `dispatch_decisions.csv` and `trip_history.csv`.
   - If no eligible unit is available:
     - Attempt pre-emption if call is P1 (BR-13).
     - Otherwise, place call in `PriorityQueue`.
   - Write snapshot to `queue_states.csv`.

2. **`EN_ROUTE`, `ON_SCENE`, `TRANSPORTING`, `AT_HOSPITAL`, `HANDOVER`**:
   - Update trip status in state machine.
   - For `TRANSPORTING`: Reserve hospital bed.
   - For `AT_HOSPITAL`: Check for diversion status; re-route if diversion occurred and ETA $> 5$ minutes.
   - Record transition in `trip_history.csv`.

3. **`AVAILABLE|call_id|unit_no|ts`**:
   - Mark unit as `AVAILABLE` at its home station base.
   - Update `available_since = ts`.
   - Record transition in `trip_history.csv`.
   - Trigger queue evaluation: If calls are waiting in `PriorityQueue`, dispatch next highest priority call.
   - Write snapshot to `queue_states.csv`.

4. **`CANCEL|call_id|ts` & `NO_PATIENT|call_id|ts`**:
   - Transition unit back to `AVAILABLE`.
   - Trigger billing calculation (determine whether call-out fee applies).
   - Re-evaluate queue.
   - Write snapshot to `queue_states.csv`.

5. **`DIVERSION|hospital_id|ts|state`**:
   - Update hospital diversion flag (`True` / `False`).
   - Inspect active transports currently en route to this hospital. If travel time remaining $> 5$ minutes, re-route to next best hospital.

6. **`PRINT_QUEUE|ts`**, **`PRINT_FLEET|ts`**, **`PRINT_COMPLIANCE|date`**:
   - Compute current state metrics and emit requested records or format compliance summaries.

---

## 6. Output Generation & Determinism

All CSV outputs are written with standard Python `csv.writer` with `lineterminator='\n'` to ensure consistent cross-platform line breaks without CRLF divergence:
- `dispatch_decisions.csv`
- `queue_states.csv`
- `trip_history.csv`
- `charges.csv`
- `compliance.csv`

Every floating-point calculation (distances) is explicitly rounded to 2 decimal places immediately, and all currency values are manipulated exclusively using `decimal.Decimal` quantized to `0.01`.
