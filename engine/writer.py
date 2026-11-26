"""
Deterministic CSV output generator for PS-066 evaluation.
Produces the exact five mandatory CSV files specified in the sample pack README:
1. dispatch_decisions.csv
   Columns: call_id, priority, decision_ts, ambulance_id, unit_no, eta_minutes, hospital_id, reasons
2. queue_states.csv
   Columns: event_line, ts, position, call_id, priority, waiting_minutes
3. trip_history.csv
   Columns: call_id, unit_no, ambulance_id, status, ts
4. charges.csv
   Columns: call_id, ambulance_type, base_charge, transport_km, km_charge, callout_fee, waiver, government_share, hospital_wait_charge, patient_amount
5. compliance.csv
   Columns: date, priority, calls, compliant, compliance_pct, median_response_minutes

Conventions:
- Plain decimals with 2 decimal places for financial amounts.
- YYYY-MM-DD HH:MM:SS format for timestamps.
- Booleans as true/false.
- Semicolon-separated list for reasons.
- Unix newline (\n) line terminators for deterministic cross-platform reproducibility.
"""
import csv
import os
from typing import List, Dict, Any


def write_dispatch_decisions(filepath: str, rows: List[Dict[str, Any]]) -> None:
    headers = [
        "call_id",
        "priority",
        "decision_ts",
        "ambulance_id",
        "unit_no",
        "eta_minutes",
        "hospital_id",
        "reasons",
    ]
    with open(filepath, "w", newline="\n", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "call_id": r.get("call_id", ""),
                "priority": r.get("priority", ""),
                "decision_ts": r.get("decision_ts", ""),
                "ambulance_id": r.get("ambulance_id", ""),
                "unit_no": r.get("unit_no", ""),
                "eta_minutes": r.get("eta_minutes", ""),
                "hospital_id": r.get("hospital_id", ""),
                "reasons": r.get("reasons", ""),
            })


def write_queue_states(filepath: str, rows: List[Dict[str, Any]]) -> None:
    headers = [
        "event_line",
        "ts",
        "position",
        "call_id",
        "priority",
        "waiting_minutes",
    ]
    with open(filepath, "w", newline="\n", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "event_line": r.get("event_line", ""),
                "ts": r.get("ts", ""),
                "position": r.get("position", ""),
                "call_id": r.get("call_id", ""),
                "priority": r.get("priority", ""),
                "waiting_minutes": r.get("waiting_minutes", ""),
            })


def write_trip_history(filepath: str, rows: List[Dict[str, Any]]) -> None:
    headers = [
        "call_id",
        "unit_no",
        "ambulance_id",
        "status",
        "ts",
    ]
    with open(filepath, "w", newline="\n", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "call_id": r.get("call_id", ""),
                "unit_no": r.get("unit_no", ""),
                "ambulance_id": r.get("ambulance_id", ""),
                "status": r.get("status", ""),
                "ts": r.get("ts", ""),
            })


def write_charges(filepath: str, rows: List[Dict[str, Any]]) -> None:
    headers = [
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
    with open(filepath, "w", newline="\n", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "call_id": r.get("call_id", ""),
                "ambulance_type": r.get("ambulance_type", ""),
                "base_charge": f"{r.get('base_charge', 0):.2f}",
                "transport_km": f"{r.get('transport_km', 0):.2f}",
                "km_charge": f"{r.get('km_charge', 0):.2f}",
                "callout_fee": f"{r.get('callout_fee', 0):.2f}",
                "waiver": f"{r.get('waiver', 0):.2f}",
                "government_share": f"{r.get('government_share', 0):.2f}",
                "hospital_wait_charge": f"{r.get('hospital_wait_charge', 0):.2f}",
                "patient_amount": f"{r.get('patient_amount', 0):.2f}",
            })


def write_compliance(filepath: str, rows: List[Dict[str, Any]]) -> None:
    headers = [
        "date",
        "priority",
        "calls",
        "compliant",
        "compliance_pct",
        "median_response_minutes",
    ]
    with open(filepath, "w", newline="\n", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "date": r.get("date", ""),
                "priority": r.get("priority", ""),
                "calls": r.get("calls", 0),
                "compliant": r.get("compliant", 0),
                "compliance_pct": f"{r.get('compliance_pct', 0.0):.2f}",
                "median_response_minutes": f"{r.get('median_response_minutes', 0.0):.2f}",
            })
