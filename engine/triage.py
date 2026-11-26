"""
Triage classification, symptom escalation, and age adjustment.
Strictly implements BR-01, BR-02, BR-03, BR-04, BR-05, and DEC-01.
"""
from dataclasses import dataclass
from typing import Optional, Set
from .models import (
    Call,
    ComplaintCategory,
    Priority,
    AmbulanceType,
    HospitalSpecialty,
)

# Baseline Priority Mapping (BR-01)
BASELINE_PRIORITY = {
    # P1 (Life-threatening)
    ComplaintCategory.CARDIAC_ARREST: Priority.P1,
    ComplaintCategory.UNRESPONSIVE: Priority.P1,
    ComplaintCategory.MAJOR_TRAUMA: Priority.P1,
    # P2 (Emergency)
    ComplaintCategory.CHEST_PAIN: Priority.P2,
    ComplaintCategory.STROKE_SYMPTOMS: Priority.P2,
    ComplaintCategory.SEVERE_BLEEDING: Priority.P2,
    ComplaintCategory.OBSTETRIC_EMERGENCY: Priority.P2,
    ComplaintCategory.NEONATAL_DISTRESS: Priority.P2,
    # P3 (Urgent)
    ComplaintCategory.BREATHING_DIFFICULTY: Priority.P3,
    ComplaintCategory.FRACTURE: Priority.P3,
    ComplaintCategory.MODERATE_PAIN: Priority.P3,
    ComplaintCategory.FEVER_WITH_RISK: Priority.P3,
    # P4 (Non-urgent)
    ComplaintCategory.MINOR_INJURY: Priority.P4,
    ComplaintCategory.FEVER: Priority.P4,
    ComplaintCategory.OTHER: Priority.P4,
}

# Specialty Requirements (BR-14 / Sample data README)
COMPLAINT_SPECIALTY_MAP = {
    ComplaintCategory.CARDIAC_ARREST: HospitalSpecialty.CARDIAC,
    ComplaintCategory.CHEST_PAIN: HospitalSpecialty.CARDIAC,
    ComplaintCategory.STROKE_SYMPTOMS: HospitalSpecialty.STROKE,
    ComplaintCategory.MAJOR_TRAUMA: HospitalSpecialty.TRAUMA,
    ComplaintCategory.SEVERE_BLEEDING: HospitalSpecialty.TRAUMA,
    ComplaintCategory.FRACTURE: HospitalSpecialty.TRAUMA,
    ComplaintCategory.OBSTETRIC_EMERGENCY: HospitalSpecialty.OBSTETRIC,
    ComplaintCategory.NEONATAL_DISTRESS: HospitalSpecialty.NEONATAL,
}


@dataclass(frozen=True)
class TriageResult:
    call_id: str
    priority: Priority
    required_ambulance_type: AmbulanceType
    required_specialty: HospitalSpecialty
    units_required: int
    is_cyanosis_escalated: bool = False
    is_age_escalated: bool = False


def determine_units_required(patients: int) -> int:
    """
    Multi-patient incident sizing (BR-05):
    1 patient -> 1 unit
    Each additional 2 patients beyond the first -> +1 unit
    units = 1 + floor((patients - 1) / 2)
    """
    if patients <= 1:
        return 1
    return 1 + ((patients - 1) // 2)


def triage_call(call: Call) -> TriageResult:
    """
    Performs complete clinical triage:
    1. Baseline priority classification from complaint category (BR-01).
    2. Symptom flag escalation: CYANOSIS escalates BREATHING_DIFFICULTY P3 -> P1 (BR-02).
    3. Age vulnerability escalation: P4 escalated to P3 if age >= 75 or age < 1 (BR-03 & DEC-01).
    4. Required ambulance type (BR-04).
    5. Required hospital specialty (BR-14).
    6. Units required (BR-05).
    """
    base_priority = BASELINE_PRIORITY[call.complaint_category]
    priority = base_priority
    is_cyanosis_escalated = False
    is_age_escalated = False

    # BR-02: Cyanosis Symptom Escalation
    if call.complaint_category == ComplaintCategory.BREATHING_DIFFICULTY:
        if "CYANOSIS" in call.symptom_flags:
            priority = Priority.P1
            is_cyanosis_escalated = True

    # BR-03 & DEC-01: Age Vulnerability Escalation (Only escalates P4 -> P3)
    if priority == Priority.P4 and call.caller_reported_age is not None:
        age = call.caller_reported_age
        # >= 75 (EC-01) or < 1 (infant)
        if age >= 75 or age < 1:
            priority = Priority.P3
            is_age_escalated = True

    # BR-04: Capability Matching
    if call.complaint_category == ComplaintCategory.NEONATAL_DISTRESS:
        required_amb_type = AmbulanceType.NEONATAL
    elif priority in (Priority.P1, Priority.P2):
        required_amb_type = AmbulanceType.ALS
    else:
        required_amb_type = AmbulanceType.BLS

    # Required Hospital Specialty
    required_specialty = COMPLAINT_SPECIALTY_MAP.get(
        call.complaint_category, HospitalSpecialty.GENERAL
    )

    # BR-05: Multi-patient Units
    units_needed = determine_units_required(call.patients)

    return TriageResult(
        call_id=call.call_id,
        priority=priority,
        required_ambulance_type=required_amb_type,
        required_specialty=required_specialty,
        units_required=units_needed,
        is_cyanosis_escalated=is_cyanosis_escalated,
        is_age_escalated=is_age_escalated,
    )
