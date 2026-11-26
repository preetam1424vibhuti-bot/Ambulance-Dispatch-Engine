"""
Unit tests for CSV loaders and data parsing against sample-data files.
"""
import os
from engine.loader import (
    load_ambulances,
    load_hospitals,
    load_hospital_beds,
    load_crews,
    load_crew_shifts,
    load_calls,
)
from engine.models import AmbulanceType, Priority
from engine.triage import triage_call

SAMPLE_DATA_DIR = "sample-data"


def test_load_ambulances():
    path = os.path.join(SAMPLE_DATA_DIR, "ambulances.csv")
    ambs = load_ambulances(path)
    assert len(ambs) == 12
    assert "AMB-01" in ambs
    assert ambs["AMB-01"].ambulance_type == AmbulanceType.ALS
    assert ambs["AMB-01"].station_id == "STN-1"
    assert ambs["AMB-01"].registration_no == "KA01G2951"


def test_load_hospitals():
    path = os.path.join(SAMPLE_DATA_DIR, "hospitals.csv")
    hosps = load_hospitals(path)
    assert len(hosps) == 8
    assert "HSP-01" in hosps
    assert "TRAUMA" in hosps["HSP-01"].specialties
    assert not hosps["HSP-01"].on_diversion


def test_load_hospital_beds():
    path = os.path.join(SAMPLE_DATA_DIR, "hospital_beds.csv")
    beds = load_hospital_beds(path)
    assert len(beds) == 23
    assert beds[("HSP-01", "TRAUMA")] == 12


def test_load_crews():
    path = os.path.join(SAMPLE_DATA_DIR, "crews.csv")
    crews = load_crews(path)
    assert len(crews) == 20
    assert crews["CRW-01"].crew_lead == "Shruthi Jain"


def test_load_crew_shifts():
    path = os.path.join(SAMPLE_DATA_DIR, "crew_shifts.csv")
    shifts = load_crew_shifts(path)
    assert len(shifts) == 41
    assert shifts[0].crew_id == "CRW-01"
    assert shifts[0].ambulance_id == "AMB-01"


def test_load_calls():
    path = os.path.join(SAMPLE_DATA_DIR, "calls.csv")
    calls = load_calls(path)
    assert len(calls) == 150
    assert "CALL-0001" in calls
    call1 = calls["CALL-0001"]
    assert call1.bpl is True
    assert call1.government_referred is False
    assert call1.patients == 1

    # Verify CALL-0003 (age 75) is escalated to P3
    call3 = calls["CALL-0003"]
    assert call3.caller_reported_age == 75
    triage3 = triage_call(call3)
    assert triage3.priority == Priority.P3

    # Verify CALL-0002 (CYANOSIS) is escalated to P1
    call2 = calls["CALL-0002"]
    assert "CYANOSIS" in call2.symptom_flags
    triage2 = triage_call(call2)
    assert triage2.priority == Priority.P1
