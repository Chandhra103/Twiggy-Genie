"""Delivery ETA computation, shared by the API, MCP server, and agent.

ETA = dish prep time + travel time, where travel time assumes a rider
speed of 20 km/h over the great-circle (haversine) distance between the
restaurant and the user.

Location fallback (when the user has no lat/lng, e.g. eval users):
the centroid of the user's city if known, otherwise the restaurant's
city centroid, and finally a fixed 5 km distance.
"""

from __future__ import annotations

import math

SPEED_KMH = 20.0
DEFAULT_DISTANCE_KM = 5.0
EARTH_RADIUS_KM = 6371.0
MAX_ETA_MINUTES = 120

# Approximate city centres for the 6 Twiggy cities (fallback user location).
CITY_CENTROIDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.7041, 77.1025),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km between two lat/lng points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def travel_time_minutes(distance_km: float, speed_kmh: float = SPEED_KMH) -> float:
    """Minutes to cover ``distance_km`` at ``speed_kmh``."""
    return distance_km / speed_kmh * 60


def eta_minutes(
    prep_minutes: int | None,
    restaurant_lat: float | None,
    restaurant_lng: float | None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    restaurant_city: str | None = None,
    speed_kmh: float = SPEED_KMH,
) -> int:
    """Total ETA in whole minutes: prep + travel.

    If the user location is unknown, falls back to the user's city
    centroid, then the restaurant's city centroid, and finally to a
    fixed ``DEFAULT_DISTANCE_KM``. The result is capped at
    ``MAX_ETA_MINUTES`` so cross-city fallbacks never produce absurd ETAs.
    """
    prep = int(prep_minutes or 0)

    lat, lng = user_lat, user_lng
    if (lat is None or lng is None) and (user_city or restaurant_city):
        centroid = CITY_CENTROIDS.get(
            ((user_city or restaurant_city) or "").strip().lower()
        )
        if centroid is not None:
            lat, lng = centroid

    if (
        restaurant_lat is None
        or restaurant_lng is None
        or lat is None
        or lng is None
    ):
        distance_km = DEFAULT_DISTANCE_KM
    else:
        distance_km = haversine_km(
            float(restaurant_lat), float(restaurant_lng),
            float(lat), float(lng),
        )

    eta = int(round(prep + travel_time_minutes(distance_km, speed_kmh)))
    return min(eta, MAX_ETA_MINUTES)
