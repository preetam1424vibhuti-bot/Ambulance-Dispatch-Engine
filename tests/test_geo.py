"""
Unit tests for distance and ETA calculations (BR-08, BR-09) and exact boundary checks.
"""
import math
from datetime import datetime
from engine.geo import (
    haversine_distance,
    get_speed_for_timestamp,
    calculate_eta_minutes,
    NORMAL_SPEED_KMH,
    PEAK_SPEED_KMH,
)


def test_haversine_distance_zero():
    # Distance from a point to itself must be exactly 0.00
    lat, lon = 12.971600, 77.594600
    assert haversine_distance(lat, lon, lat, lon) == 0.0


def test_haversine_distance_known_coordinates():
    # STN-1 (12.971600, 77.594600) to CALL-0001 (12.989521, 77.605218)
    d = haversine_distance(12.971600, 77.594600, 12.989521, 77.605218)
    assert isinstance(d, float)
    assert d == round(d, 2)
    assert 2.20 <= d <= 2.45


def test_speed_regimes_exact_boundaries():
    # Morning peak: [08:00:00, 11:00:00) -> 20 km/h
    # Just before 08:00:00 -> 30 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 7, 59, 59)) == NORMAL_SPEED_KMH
    # Exactly at 08:00:00 -> Peak 20 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 8, 0, 0)) == PEAK_SPEED_KMH
    # Inside morning peak (09:30:00) -> Peak 20 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 9, 30, 0)) == PEAK_SPEED_KMH
    # Just before 11:00:00 (10:59:59) -> Peak 20 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 10, 59, 59)) == PEAK_SPEED_KMH
    # Exactly at 11:00:00 -> Normal 30 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 11, 0, 0)) == NORMAL_SPEED_KMH

    # Afternoon off-peak (14:00:00) -> Normal 30 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 14, 0, 0)) == NORMAL_SPEED_KMH
    # Just before 17:00:00 -> Normal 30 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 16, 59, 59)) == NORMAL_SPEED_KMH

    # Evening peak: [17:00:00, 21:00:00) -> 20 km/h
    # Exactly at 17:00:00 -> Peak 20 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 17, 0, 0)) == PEAK_SPEED_KMH
    # Inside evening peak (19:00:00) -> Peak 20 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 19, 0, 0)) == PEAK_SPEED_KMH
    # Just before 21:00:00 (20:59:59) -> Peak 20 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 20, 59, 59)) == PEAK_SPEED_KMH
    # Exactly at 21:00:00 -> Normal 30 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 21, 0, 0)) == NORMAL_SPEED_KMH

    # Night hours: 03:00:00 -> Normal 30 km/h
    assert get_speed_for_timestamp(datetime(2026, 10, 7, 3, 0, 0)) == NORMAL_SPEED_KMH


def test_calculate_eta_minutes_and_ceil_rounding():
    # Normal speed (30 km/h):
    # Distance: 5.0 km -> (5.0 / 30) * 60 + 2 = 10.0 + 2 = 12.0 -> ceil = 12 min
    ts_normal = datetime(2026, 10, 7, 12, 0, 0)
    assert calculate_eta_minutes(5.0, ts_normal) == 12

    # Rounding boundary check:
    # Distance: 5.01 km at 30 km/h -> (5.01 / 30) * 60 + 2 = 10.02 + 2 = 12.02 -> ceil = 13 min
    assert calculate_eta_minutes(5.01, ts_normal) == 13

    # Distance: 4.99 km at 30 km/h -> (4.99 / 30) * 60 + 2 = 9.98 + 2 = 11.98 -> ceil = 12 min
    assert calculate_eta_minutes(4.99, ts_normal) == 12

    # Peak speed (20 km/h):
    # Distance: 5.0 km at 20 km/h -> (5.0 / 20) * 60 + 2 = 15.0 + 2 = 17.0 -> ceil = 17 min
    ts_peak = datetime(2026, 10, 7, 8, 30, 0)
    assert calculate_eta_minutes(5.0, ts_peak) == 17

    # EC-04 Verification:
    # 05:10 night call (normal speed = 30 km/h) with scene 7.05 km from base:
    # (7.05 / 30) * 60 + 2 = 14.1 + 2 = 16.1 -> ceil = 17 minutes! Matches EC-04 exactly!
    ts_ec04 = datetime(2026, 10, 8, 5, 10, 0)
    assert calculate_eta_minutes(7.05, ts_ec04) == 17
