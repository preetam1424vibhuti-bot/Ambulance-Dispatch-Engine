"""
Unit tests for triage, symptom escalation, and age adjustment (BR-01..03, DEC-01).
"""
from datetime import datetime
from decimal import Decimal
from engine.models import Call, ComplaintCategory, Priority, AmbulanceType, HospitalSpecialty
from engine.triage import triage_call, determine_units_required


def make_call(
    call_id="CALL-0001",
    complaint=ComplaintCategory.MINOR_INJURY,
    flags=None,
    age=35,
    patients=1,
):
    return Call(
        call_id=call_id,
        call_ts=datetime(2026, 10, 7, 10, 0, 0),
        latitude=Decimal("12.971600"),
        longitude=Decimal("77.594600"),
        complaint_category=complaint,
        symptom_flags=flags or set(),
        caller_reported_age=age,
        patients=patients,
        bpl=False,
        government_referred=False,
    )


def test_baseline_priorities():
    # P1
    assert triage_call(make_call(complaint=ComplaintCategory.CARDIAC_ARREST)).priority == Priority.P1
    assert triage_call(make_call(complaint=ComplaintCategory.UNRESPONSIVE)).priority == Priority.P1
    assert triage_call(make_call(complaint=ComplaintCategory.MAJOR_TRAUMA)).priority == Priority.P1

    # P2
    assert triage_call(make_call(complaint=ComplaintCategory.CHEST_PAIN)).priority == Priority.P2
    assert triage_call(make_call(complaint=ComplaintCategory.STROKE_SYMPTOMS)).priority == Priority.P2
    assert triage_call(make_call(complaint=ComplaintCategory.SEVERE_BLEEDING)).priority == Priority.P2
    assert triage_call(make_call(complaint=ComplaintCategory.OBSTETRIC_EMERGENCY)).priority == Priority.P2
    assert triage_call(make_call(complaint=ComplaintCategory.NEONATAL_DISTRESS)).priority == Priority.P2

    # P3
    assert triage_call(make_call(complaint=ComplaintCategory.BREATHING_DIFFICULTY)).priority == Priority.P3
    assert triage_call(make_call(complaint=ComplaintCategory.FRACTURE)).priority == Priority.P3
    assert triage_call(make_call(complaint=ComplaintCategory.MODERATE_PAIN)).priority == Priority.P3
    assert triage_call(make_call(complaint=ComplaintCategory.FEVER_WITH_RISK)).priority == Priority.P3

    # P4
    assert triage_call(make_call(complaint=ComplaintCategory.MINOR_INJURY)).priority == Priority.P4
    assert triage_call(make_call(complaint=ComplaintCategory.FEVER)).priority == Priority.P4
    assert triage_call(make_call(complaint=ComplaintCategory.OTHER)).priority == Priority.P4


def test_cyanosis_escalation():
    # Without cyanosis -> P3
    c1 = make_call(complaint=ComplaintCategory.BREATHING_DIFFICULTY)
    res1 = triage_call(c1)
    assert res1.priority == Priority.P3
    assert not res1.is_cyanosis_escalated

    # With cyanosis -> P1
    c2 = make_call(complaint=ComplaintCategory.BREATHING_DIFFICULTY, flags={"CYANOSIS"})
    res2 = triage_call(c2)
    assert res2.priority == Priority.P1
    assert res2.is_cyanosis_escalated
    assert res2.required_ambulance_type == AmbulanceType.ALS


def test_age_escalation_boundary_ec01():
    # Age 74 with MINOR_INJURY -> P4 (not escalated)
    c74 = make_call(complaint=ComplaintCategory.MINOR_INJURY, age=74)
    res74 = triage_call(c74)
    assert res74.priority == Priority.P4
    assert not res74.is_age_escalated

    # Age 75 with MINOR_INJURY (EC-01) -> escalated to P3
    c75 = make_call(complaint=ComplaintCategory.MINOR_INJURY, age=75)
    res75 = triage_call(c75)
    assert res75.priority == Priority.P3
    assert res75.is_age_escalated

    # Age 76 with FEVER -> escalated to P3
    c76 = make_call(complaint=ComplaintCategory.FEVER, age=76)
    res76 = triage_call(c76)
    assert res76.priority == Priority.P3
    assert res76.is_age_escalated


def test_infant_age_escalation():
    # Age 0 (infant) with FEVER -> escalated to P3
    c0 = make_call(complaint=ComplaintCategory.FEVER, age=0)
    res0 = triage_call(c0)
    assert res0.priority == Priority.P3
    assert res0.is_age_escalated


def test_missing_age_no_escalation():
    # Age None with FEVER -> remains P4
    c_none = make_call(complaint=ComplaintCategory.FEVER, age=None)
    res_none = triage_call(c_none)
    assert res_none.priority == Priority.P4
    assert not res_none.is_age_escalated


def test_multi_patient_sizing():
    assert determine_units_required(1) == 1
    assert determine_units_required(2) == 1 + (1 // 2) == 1
    # 3 patients -> 1 + (2 // 2) = 2
    assert determine_units_required(3) == 2
    # 4 patients -> 1 + (3 // 2) = 2
    assert determine_units_required(4) == 2
    # 5 patients -> 1 + (4 // 2) = 3
    assert determine_units_required(5) == 3


def test_specialty_and_capability_mapping():
    c_cardiac = make_call(complaint=ComplaintCategory.CARDIAC_ARREST)
    res_cardiac = triage_call(c_cardiac)
    assert res_cardiac.required_ambulance_type == AmbulanceType.ALS
    assert res_cardiac.required_specialty == HospitalSpecialty.CARDIAC

    c_neonatal = make_call(complaint=ComplaintCategory.NEONATAL_DISTRESS)
    res_neonatal = triage_call(c_neonatal)
    assert res_neonatal.required_ambulance_type == AmbulanceType.NEONATAL
    assert res_neonatal.required_specialty == HospitalSpecialty.NEONATAL
