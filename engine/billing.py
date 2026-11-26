"""
Financial billing calculation engine (BR-19..22, DEC-02, DEC-08, DEC-09, FIN-01).
Authoritative rules:
- Base Charges (including first 10.00 km):
    * BLS: 1500.00
    * ALS: 3000.00
    * NEONATAL: 4500.00
- Distance Charge (km_charge):
    * First 10.00 km included in base charge.
    * Above 10.00 km: 25.00 per km (on transport_km rounded to 2 decimal places).
      max(0.00, transport_km - 10.00) * 25.00
- Call-out fee:
    * Applies if dispatched unit reached scene (ON_SCENE) and call ends in:
        - NO_PATIENT
        - CANCEL at or after ON_SCENE (EC-07: cancel_ts >= on_scene_ts)
      Amount: 500.00
    * If cancelled prior to ON_SCENE: 0.00
- Hospital Turnaround / Waiting Charges (hospital_wait_charge):
    * Free allowance: 30 minutes (AT_HOSPITAL to HANDOVER).
    * If wait <= 30 min: 0.00
    * If wait > 30 min: billed at 200.00 per 15-minute block (ceil((wait - 30) / 15) * 200.00)
    * Billed to the receiving hospital, does not increase patient_amount.
- Waivers & Subsidies:
    * BPL Patient Waiver (calls.csv row 1 / extra trap):
        - If bpl == True: 100% of patient charges (base + km + callout) waived.
          waiver = base_charge + km_charge + callout_fee, patient_amount = 0.00
    * Government-Referred Calls:
        - If government_referred == True:
            - If transported: government covers 50% of the patient transport fee (base + km).
            - If NO_PATIENT: government covers 100% of the callout fee (500.00) -> patient_amount = 0.00.
"""
import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from .models import AmbulanceType, Priority

BASE_CHARGES = {
    AmbulanceType.BLS: Decimal("1500.00"),
    AmbulanceType.ALS: Decimal("3000.00"),
    AmbulanceType.NEONATAL: Decimal("4500.00"),
}
KM_RATE = Decimal("25.00")
FREE_KM = Decimal("10.00")
CALLOUT_FEE_AMOUNT = Decimal("500.00")
WAIT_BLOCK_RATE = Decimal("200.00")
FREE_WAIT_MINUTES = 30
WAIT_BLOCK_MINUTES = 15
TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True)
class CallBillingRecord:
    call_id: str
    ambulance_type: str
    base_charge: Decimal
    transport_km: Decimal
    km_charge: Decimal
    callout_fee: Decimal
    waiver: Decimal
    government_share: Decimal
    hospital_wait_charge: Decimal
    patient_amount: Decimal


def quantize_money(amount: Decimal) -> Decimal:
    """Format decimal strictly to 2 decimal places."""
    return amount.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_km_charge(transport_km: Decimal) -> Decimal:
    """Distance above 10 km billed at Rs 25.00 / km."""
    chargeable_km = max(Decimal("0.00"), transport_km - FREE_KM)
    return quantize_money(chargeable_km * KM_RATE)


def calculate_hospital_wait_charge(wait_minutes: int) -> Decimal:
    """
    Hospital wait charge (EC-08):
    - wait <= 30 min: 0.00
    - wait > 30 min: ceil((wait - 30) / 15) * 200.00
    """
    if wait_minutes <= FREE_WAIT_MINUTES:
        return Decimal("0.00")

    excess_minutes = wait_minutes - FREE_WAIT_MINUTES
    blocks = math.ceil(excess_minutes / WAIT_BLOCK_MINUTES)
    return quantize_money(Decimal(blocks) * WAIT_BLOCK_RATE)


def calculate_call_charges(
    call_id: str,
    ambulance_type: AmbulanceType,
    transport_km: Optional[Decimal],
    is_cancelled: bool,
    reached_scene: bool,
    is_no_patient: bool,
    wait_minutes: int,
    is_bpl: bool,
    is_government_referred: bool,
    priority: Optional[Priority] = None,
) -> CallBillingRecord:
    """
    Calculates final charges and returns structured CallBillingRecord.
    """
    amb_type_str = ambulance_type.value

    # 1. Base charge & KM charge
    if transport_km is not None and not is_cancelled and not is_no_patient:
        # Full transport trip
        base_charge = quantize_money(BASE_CHARGES[ambulance_type])
        km_distance = quantize_money(transport_km)
        km_charge = calculate_km_charge(km_distance)
        callout_fee = Decimal("0.00")
    else:
        # No transport occurred
        base_charge = Decimal("0.00")
        km_distance = Decimal("0.00")
        km_charge = Decimal("0.00")

        # 2. Callout fee rule (BR-20, DEC-02, EC-07)
        if reached_scene and (is_no_patient or is_cancelled):
            callout_fee = quantize_money(CALLOUT_FEE_AMOUNT)
        else:
            callout_fee = Decimal("0.00")

    # 3. Hospital wait charge (billed to receiving hospital)
    hospital_wait_charge = calculate_hospital_wait_charge(wait_minutes)

    # Gross patient-facing charges before subsidies/waivers
    gross_patient_charges = base_charge + km_charge + callout_fee

    # 4. Waivers and Government Subsidies (BR-22 & sample traps)
    waiver = Decimal("0.00")
    gov_share = Decimal("0.00")

    if is_bpl:
        # BPL patient: 100% waiver of patient charges (e.g. CALL-0001)
        waiver = gross_patient_charges
        patient_amount = Decimal("0.00")
    elif is_government_referred:
        if is_no_patient and callout_fee > Decimal("0.00"):
            # Government covers 100% of call-out fee on no-patient (commands.txt line 71)
            gov_share = callout_fee
            patient_amount = Decimal("0.00")
        else:
            # 50% government subsidy on transport
            gov_share = quantize_money((base_charge + km_charge) * Decimal("0.50"))
            patient_amount = quantize_money(gross_patient_charges - gov_share)
    else:
        patient_amount = gross_patient_charges

    return CallBillingRecord(
        call_id=call_id,
        ambulance_type=amb_type_str,
        base_charge=base_charge,
        transport_km=km_distance,
        km_charge=km_charge,
        callout_fee=callout_fee,
        waiver=waiver,
        government_share=gov_share,
        hospital_wait_charge=hospital_wait_charge,
        patient_amount=patient_amount,
    )
