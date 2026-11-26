"""
Geodesic distance and ETA calculation utilities.
Strictly follows official PS-066 specifications and sample-data README:
- Haversine formula with Earth radius R = 6371.0 km, rounded to 2 decimal places.
- Normal speed: 30.0 km/h.
- Peak speed: 20.0 km/h during peak traffic hours:
    * Morning peak: 08:00:00 to 10:59:59 (inclusive, i.e., [08:00, 11:00))
    * Evening peak: 17:00:00 to 20:59:59 (inclusive, i.e., [17:00, 21:00))
- Turnout buffer: 2 minutes.
- Formula: ceil((distance / speed) * 60 + 2)
"""
import math
from datetime import datetime, time
from decimal import Decimal
from typing import Union

EARTH_RADIUS_KM = 6371.0
NORMAL_SPEED_KMH = 30.0
PEAK_SPEED_KMH = 20.0
TURNOUT_BUFFER_MINUTES = 2


def haversine_distance(
    lat1: Union[float, Decimal, str],
    lon1: Union[float, Decimal, str],
    lat2: Union[float, Decimal, str],
    lon2: Union[float, Decimal, str],
    radius: float = EARTH_RADIUS_KM,
) -> float:
    """
    Calculate the great circle distance between two points on the earth in km.
    Returns float rounded strictly to 2 decimal places.
    """
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    delta_phi = math.radians(float(lat2) - float(lat1))
    delta_lambda = math.radians(float(lon2) - float(lon1))

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    # Clamp a within [0, 1] to avoid math domain errors due to floating point precision
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.asin(math.sqrt(a))
    distance = radius * c
    return round(distance, 2)


def get_speed_for_timestamp(ts: datetime) -> float:
    """
    Determines speed regime based on timestamp:
    - Peak speed: 20.0 km/h from 08:00:00 to 10:59:59 and 17:00:00 to 20:59:59
    - Normal speed: 30.0 km/h during all other hours (including off-peak day and night)
    """
    t = ts.time()
    morning_peak_start = time(8, 0, 0)
    morning_peak_end = time(11, 0, 0)

    evening_peak_start = time(17, 0, 0)
    evening_peak_end = time(21, 0, 0)

    if morning_peak_start <= t < morning_peak_end:
        return PEAK_SPEED_KMH
    if evening_peak_start <= t < evening_peak_end:
        return PEAK_SPEED_KMH

    return NORMAL_SPEED_KMH


def calculate_eta_minutes(
    distance_km: float,
    decision_ts: datetime,
) -> int:
    """
    Calculates ETA in minutes using:
    ceil((distance / speed) * 60 + 2)
    where speed is determined at decision_ts.
    """
    speed = get_speed_for_timestamp(decision_ts)
    raw_minutes = (distance_km / speed) * 60.0 + TURNOUT_BUFFER_MINUTES
    return math.ceil(raw_minutes)
