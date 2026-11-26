"""
Integration tests for PS-066 Ambulance Dispatch and Priority Queueing Engine.
Tests:
- Full simulation against official sample-data pack.
- Verification of all 5 mandatory output CSV files.
- Header validation, non-empty row counts, and schema compliance.
- Deterministic output verification across repeated runs.
"""
import csv
import os
import shutil
from engine.engine import SimulationEngine

SAMPLE_DATA_DIR = "sample-data"
COMMANDS_FILE = os.path.join(SAMPLE_DATA_DIR, "commands.txt")
TEST_OUTPUT_DIR = "test_outputs"


def test_end_to_end_simulation():
    if os.path.exists(TEST_OUTPUT_DIR):
        shutil.rmtree(TEST_OUTPUT_DIR)

    engine = SimulationEngine(SAMPLE_DATA_DIR)
    outputs = engine.run_simulation(COMMANDS_FILE, TEST_OUTPUT_DIR)

    # 1. Check all 5 files exist
    assert os.path.isfile(outputs["dispatch_decisions"])
    assert os.path.isfile(outputs["queue_states"])
    assert os.path.isfile(outputs["trip_history"])
    assert os.path.isfile(outputs["charges"])
    assert os.path.isfile(outputs["compliance"])

    # 2. Check dispatch_decisions.csv headers and rows
    with open(outputs["dispatch_decisions"], "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == [
            "call_id",
            "priority",
            "decision_ts",
            "ambulance_id",
            "unit_no",
            "eta_minutes",
            "hospital_id",
            "reasons",
        ]
        rows = list(reader)
        # Should have at least 150 rows (for 150 calls, plus second units)
        assert len(rows) >= 150

    # 3. Check queue_states.csv headers and content
    with open(outputs["queue_states"], "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == [
            "event_line",
            "ts",
            "position",
            "call_id",
            "priority",
            "waiting_minutes",
        ]

    # 4. Check trip_history.csv headers and content
    with open(outputs["trip_history"], "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == [
            "call_id",
            "unit_no",
            "ambulance_id",
            "status",
            "ts",
        ]
        rows = list(reader)
        assert len(rows) > 0, "trip_history.csv should contain status rows"

    # 5. Check charges.csv headers and exact row count (150 calls)
    with open(outputs["charges"], "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == [
            "call_id",
            "ambulance_type",
            "base_charge",
            "transport_km",
            "km_charge",
            "callout_fee",
            "waiver",
            "government_share",
            "hospital_wait_charge",
            "patient_amount",
        ]
        rows = list(reader)
        assert len(rows) == 150  # Exactly one row per call

    # 6. Check compliance.csv headers and content (2 PRINT_COMPLIANCE commands * 4 priorities = 8 rows)
    with open(outputs["compliance"], "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == [
            "date",
            "priority",
            "calls",
            "compliant",
            "compliance_pct",
            "median_response_minutes",
        ]
        rows = list(reader)
        assert len(rows) == 8  # 2 dates * 4 priorities (P1, P2, P3, P4)

    # Clean up test output dir
    shutil.rmtree(TEST_OUTPUT_DIR)


def test_deterministic_reproducibility():
    dir1 = "test_run1"
    dir2 = "test_run2"

    for d in (dir1, dir2):
        if os.path.exists(d):
            shutil.rmtree(d)

    e1 = SimulationEngine(SAMPLE_DATA_DIR)
    e1.run_simulation(COMMANDS_FILE, dir1)

    e2 = SimulationEngine(SAMPLE_DATA_DIR)
    e2.run_simulation(COMMANDS_FILE, dir2)

    files = [
        "dispatch_decisions.csv",
        "queue_states.csv",
        "trip_history.csv",
        "charges.csv",
        "compliance.csv",
    ]

    for fname in files:
        f1 = os.path.join(dir1, fname)
        f2 = os.path.join(dir2, fname)
        with open(f1, "rb") as fp1, open(f2, "rb") as fp2:
            assert fp1.read() == fp2.read(), f"File {fname} differed across repeated runs!"

    shutil.rmtree(dir1)
    shutil.rmtree(dir2)
