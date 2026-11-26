"""
Unit tests for billing, decimal math, callout fees (EC-07), turnaround wait charges (EC-08),
BPL waivers, and government referral subsidies.
Official tariffs: BLS: 1500.00, ALS: 3000.00, NEONATAL: 4500.00.
"""
from decimal import Decimal
from engine.models import AmbulanceType
from engine.billing import (
    calculate_call_charges,
    calculate_hospital_wait_charge,
    calculate_km_charge,
)


def test_base_tariffs_and_km_charges():
    # ALS (3000.00 base), 8.5 km (within 10 km -> 0.00 km charge)
    rec_als = calculate_call_charges(
        call_id="CALL-0001",
        ambulance_type=AmbulanceType.ALS,
        transport_km=Decimal("8.50"),
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=False,
        wait_minutes=15,
        is_bpl=False,
        is_government_referred=False,
    )
    assert rec_als.base_charge == Decimal("3000.00")
    assert rec_als.km_charge == Decimal("0.00")
    assert rec_als.callout_fee == Decimal("0.00")
    assert rec_als.patient_amount == Decimal("3000.00")

    # BLS (1500.00 base), 14.50 km (4.50 km * 25.00 = 112.50)
    rec_bls = calculate_call_charges(
        call_id="CALL-0002",
        ambulance_type=AmbulanceType.BLS,
        transport_km=Decimal("14.50"),
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=False,
        wait_minutes=20,
        is_bpl=False,
        is_government_referred=False,
    )
    assert rec_bls.base_charge == Decimal("1500.00")
    assert rec_bls.km_charge == Decimal("112.50")
    assert rec_bls.patient_amount == Decimal("1612.50")

    # NEONATAL (4500.00 base)
    rec_neo = calculate_call_charges(
        call_id="CALL-0003",
        ambulance_type=AmbulanceType.NEONATAL,
        transport_km=Decimal("10.00"),
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=False,
        wait_minutes=10,
        is_bpl=False,
        is_government_referred=False,
    )
    assert rec_neo.base_charge == Decimal("4500.00")
    assert rec_neo.km_charge == Decimal("0.00")
    assert rec_neo.patient_amount == Decimal("4500.00")


def test_hospital_turnaround_waiting_charges_ec08():
    # Exactly 30 minutes wait (EC-08) -> 0.00
    assert calculate_hospital_wait_charge(30) == Decimal("0.00")
    assert calculate_hospital_wait_charge(25) == Decimal("0.00")

    # Exactly 31 minutes wait (EC-08) -> 1 block of 15 min = 200.00
    assert calculate_hospital_wait_charge(31) == Decimal("200.00")

    # 45 minutes wait -> (45 - 30) = 15 min = 1 block = 200.00
    assert calculate_hospital_wait_charge(45) == Decimal("200.00")

    # 46 minutes wait -> (46 - 30) = 16 min = 2 blocks = 400.00
    assert calculate_hospital_wait_charge(46) == Decimal("400.00")


def test_callout_fee_and_cancellation_ec07():
    # Cancellation BEFORE on scene (reached_scene=False) -> 0.00 fee
    rec_cancel_early = calculate_call_charges(
        call_id="CALL-C1",
        ambulance_type=AmbulanceType.BLS,
        transport_km=None,
        is_cancelled=True,
        reached_scene=False,
        is_no_patient=False,
        wait_minutes=0,
        is_bpl=False,
        is_government_referred=False,
    )
    assert rec_cancel_early.callout_fee == Decimal("0.00")
    assert rec_cancel_early.patient_amount == Decimal("0.00")

    # Cancellation AT or AFTER on-scene (reached_scene=True, EC-07) -> 500.00 callout fee
    rec_cancel_scene = calculate_call_charges(
        call_id="CALL-0005",
        ambulance_type=AmbulanceType.BLS,
        transport_km=None,
        is_cancelled=True,
        reached_scene=True,
        is_no_patient=False,
        wait_minutes=0,
        is_bpl=False,
        is_government_referred=False,
    )
    assert rec_cancel_scene.callout_fee == Decimal("500.00")
    assert rec_cancel_scene.patient_amount == Decimal("500.00")

    # NO_PATIENT outcome on scene -> 500.00 callout fee
    rec_no_pat = calculate_call_charges(
        call_id="CALL-NOPAT",
        ambulance_type=AmbulanceType.ALS,
        transport_km=None,
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=True,
        wait_minutes=0,
        is_bpl=False,
        is_government_referred=False,
    )
    assert rec_no_pat.callout_fee == Decimal("500.00")
    assert rec_no_pat.patient_amount == Decimal("500.00")


def test_bpl_total_waiver():
    # BPL patient: 100% waiver on all charges
    rec_bpl = calculate_call_charges(
        call_id="CALL-0001",
        ambulance_type=AmbulanceType.ALS,
        transport_km=Decimal("15.00"),  # 3000 base + 125 km = 3125 total
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=False,
        wait_minutes=35,  # 200 hospital wait charge
        is_bpl=True,
        is_government_referred=False,
    )
    assert rec_bpl.base_charge == Decimal("3000.00")
    assert rec_bpl.km_charge == Decimal("125.00")
    assert rec_bpl.waiver == Decimal("3125.00")
    assert rec_bpl.patient_amount == Decimal("0.00")
    # Hospital wait charge remains billed to hospital
    assert rec_bpl.hospital_wait_charge == Decimal("200.00")


def test_government_referral_discounts():
    # Transported call: 50% government subsidy
    rec_gov_transport = calculate_call_charges(
        call_id="CALL-GOV1",
        ambulance_type=AmbulanceType.ALS,
        transport_km=Decimal("10.00"),  # 3000 base
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=False,
        wait_minutes=0,
        is_bpl=False,
        is_government_referred=True,
    )
    assert rec_gov_transport.base_charge == Decimal("3000.00")
    assert rec_gov_transport.government_share == Decimal("1500.00")
    assert rec_gov_transport.patient_amount == Decimal("1500.00")

    # Government referred NO_PATIENT call: 100% waiver of call-out fee (commands.txt line 71 / trap)
    rec_gov_nopat = calculate_call_charges(
        call_id="CALL-0010",
        ambulance_type=AmbulanceType.ALS,
        transport_km=None,
        is_cancelled=False,
        reached_scene=True,
        is_no_patient=True,
        wait_minutes=0,
        is_bpl=False,
        is_government_referred=True,
    )
    assert rec_gov_nopat.callout_fee == Decimal("500.00")
    assert rec_gov_nopat.government_share == Decimal("500.00")
    assert rec_gov_nopat.patient_amount == Decimal("0.00")
