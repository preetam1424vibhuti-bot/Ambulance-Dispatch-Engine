"""
Unit tests for hospital routing, diversion boundary (EC-06), bed allocation, and OVERRIDE_BEDS.
"""
from decimal import Decimal
from engine.models import Hospital, HospitalSpecialty
from engine.hospital import HospitalManager


def create_test_hospital_manager():
    # HSP-01: Trauma, General, Obstetric. Lat: 12.963000, Lon: 77.574000
    h1 = Hospital("HSP-01", "Victoria Hospital", Decimal("12.963000"), Decimal("77.574000"), {"TRAUMA", "GENERAL", "OBSTETRIC"}, on_diversion=False)
    # HSP-02: Cardiac, General. Lat: 12.980000, Lon: 77.600000
    h2 = Hospital("HSP-02", "Bowring Hospital", Decimal("12.980000"), Decimal("77.600000"), {"CARDIAC", "GENERAL"}, on_diversion=False)
    # HSP-03: Trauma, Stroke. Lat: 12.930000, Lon: 77.580000
    h3 = Hospital("HSP-03", "Jayanagar Hospital", Decimal("12.930000"), Decimal("77.580000"), {"TRAUMA", "STROKE"}, on_diversion=False)

    hospitals = {"HSP-01": h1, "HSP-02": h2, "HSP-03": h3}
    beds = {
        ("HSP-01", "TRAUMA"): 5,
        ("HSP-01", "GENERAL"): 10,
        ("HSP-02", "CARDIAC"): 4,
        ("HSP-03", "TRAUMA"): 3,
        ("HSP-03", "STROKE"): 2,
    }
    return HospitalManager(hospitals, beds)


def test_hospital_selection_by_specialty_and_beds():
    mgr = create_test_hospital_manager()
    scene_lat = Decimal("12.960000")
    scene_lon = Decimal("77.570000")

    # TRAUMA: Both HSP-01 and HSP-03 have trauma beds. HSP-01 is closer.
    res = mgr.select_hospital(scene_lat, scene_lon, HospitalSpecialty.TRAUMA)
    assert res is not None
    hosp, dist, is_override = res
    assert hosp.hospital_id == "HSP-01"
    assert is_override is False

    # CARDIAC: Only HSP-02 has cardiac
    res_cardiac = mgr.select_hospital(scene_lat, scene_lon, HospitalSpecialty.CARDIAC)
    assert res_cardiac is not None
    assert res_cardiac[0].hospital_id == "HSP-02"
    assert res_cardiac[2] is False


def test_hospital_selection_respects_diversion():
    mgr = create_test_hospital_manager()
    scene_lat = Decimal("12.960000")
    scene_lon = Decimal("77.570000")

    # HSP-01 goes on diversion
    mgr.set_diversion("HSP-01", True)
    assert mgr.is_on_diversion("HSP-01") is True

    # Next nearest TRAUMA hospital is HSP-03
    res = mgr.select_hospital(scene_lat, scene_lon, HospitalSpecialty.TRAUMA)
    assert res is not None
    assert res[0].hospital_id == "HSP-03"


def test_emergency_override_beds():
    mgr = create_test_hospital_manager()
    scene_lat = Decimal("12.960000")
    scene_lon = Decimal("77.570000")

    # Consume all CARDIAC beds at HSP-02
    mgr.beds[("HSP-02", "CARDIAC")] = 0

    # Still selects HSP-02 with OVERRIDE_BEDS = True
    res = mgr.select_hospital(scene_lat, scene_lon, HospitalSpecialty.CARDIAC)
    assert res is not None
    hosp, dist, is_override = res
    assert hosp.hospital_id == "HSP-02"
    assert is_override is True


def test_en_route_diversion_boundary_ec06():
    mgr = create_test_hospital_manager()
    scene_lat = Decimal("12.960000")
    scene_lon = Decimal("77.570000")

    # Case 1: Exactly 5 minutes away (EC-06)
    # Remaining time <= 5 -> NO re-route!
    should_reroute, new_hosp = mgr.evaluate_en_route_diversion(
        diverted_hospital_id="HSP-01",
        current_hospital_id="HSP-01",
        remaining_travel_minutes=5,
        scene_lat=scene_lat,
        scene_lon=scene_lon,
        specialty=HospitalSpecialty.TRAUMA,
    )
    assert should_reroute is False
    assert new_hosp is None

    # Case 2: 4 minutes away (< 5 min)
    should_reroute_4, _ = mgr.evaluate_en_route_diversion(
        diverted_hospital_id="HSP-01",
        current_hospital_id="HSP-01",
        remaining_travel_minutes=4,
        scene_lat=scene_lat,
        scene_lon=scene_lon,
        specialty=HospitalSpecialty.TRAUMA,
    )
    assert should_reroute_4 is False

    # Case 3: 6 minutes away (> 5 min) -> Must re-route!
    # First set HSP-01 on diversion in manager
    mgr.set_diversion("HSP-01", True)
    should_reroute_6, rerouted_hosp = mgr.evaluate_en_route_diversion(
        diverted_hospital_id="HSP-01",
        current_hospital_id="HSP-01",
        remaining_travel_minutes=6,
        scene_lat=scene_lat,
        scene_lon=scene_lon,
        specialty=HospitalSpecialty.TRAUMA,
    )
    assert should_reroute_6 is True
    assert rerouted_hosp is not None
    assert rerouted_hosp.hospital_id == "HSP-03"
