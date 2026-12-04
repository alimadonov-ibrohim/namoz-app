"""Nearby mosque lookup using the public OpenStreetMap Overpass API."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from ..config import settings
from .prayer import haversine_km

OVERPASS_ENDPOINTS = (
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)

USER_AGENT = "NamozApp/1.0 (prayer guide; contact: admin@namoz.uz)"
CACHE_SECONDS = 600
_CACHE: dict[tuple[float, float, float, int], tuple[float, list[dict[str, Any]]]] = {}


def _build_query(lat: float, lng: float, radius_m: int) -> str:
    return f"""
[out:json][timeout:20];
(
  node["amenity"="place_of_worship"]["religion"="muslim"](around:{radius_m},{lat},{lng});
  way["amenity"="place_of_worship"]["religion"="muslim"](around:{radius_m},{lat},{lng});
  node["building"="mosque"](around:{radius_m},{lat},{lng});
  way["building"="mosque"](around:{radius_m},{lat},{lng});
);
out center tags 60;
""".strip()


def _element_coordinates(element: dict[str, Any]) -> tuple[float, float] | None:
    if "lat" in element and "lon" in element:
        return float(element["lat"]), float(element["lon"])
    center = element.get("center") or {}
    if "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


async def _query_one(
    client: httpx.AsyncClient, endpoint: str, query: str
) -> dict[str, Any] | None:
    response = await client.post(endpoint, content=query)
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict) and isinstance(data.get("elements"), list):
        return data
    return None


async def _fetch_overpass(query: str) -> dict[str, Any] | None:
    """Query all mirrors concurrently and take the first valid answer."""

    timeout = max(4.0, settings.mosque_timeout)
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        tasks = {
            asyncio.create_task(_query_one(client, endpoint, query)): endpoint
            for endpoint in OVERPASS_ENDPOINTS
        }
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        try:
            pending = set(tasks)
            while pending:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                done, pending = await asyncio.wait(
                    pending, timeout=remaining, return_when=asyncio.FIRST_COMPLETED
                )
                if not done:
                    break
                for task in done:
                    try:
                        payload = task.result()
                    except (httpx.HTTPError, ValueError):
                        continue
                    if payload:
                        return payload
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    return None


async def find_mosques(
    latitude: float, longitude: float, radius_km: float = 3.0, limit: int = 30
) -> list[dict[str, Any]]:
    radius_m = max(200, min(int(radius_km * 1000), 20_000))
    cache_key = (round(latitude, 3), round(longitude, 3), round(radius_km, 1), limit)
    cached = _CACHE.get(cache_key)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return list(cached[1])

    query = _build_query(latitude, longitude, radius_m)
    payload = await _fetch_overpass(query)

    if not payload:
        return []

    results: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int]] = set()

    for element in payload.get("elements", []):
        coords = _element_coordinates(element)
        if coords is None:
            continue
        lat, lon = coords
        tags = element.get("tags") or {}
        name = (
            tags.get("name:uz")
            or tags.get("name:ru")
            or tags.get("name:en")
            or tags.get("name")
            or "Masjid"
        )
        dedup_key = (name.strip().lower(), round(lat * 1000), round(lon * 1000))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        results.append(
            {
                "id": f"{element.get('type', 'node')}/{element.get('id', '')}",
                "name": name,
                "latitude": lat,
                "longitude": lon,
                "distance_km": round(haversine_km(latitude, longitude, lat, lon), 3),
                "tags": {
                    key: value
                    for key, value in tags.items()
                    if key in {"name", "name:uz", "name:ru", "name:en", "addr:street", "opening_hours", "website", "phone"}
                },
            }
        )

    results.sort(key=lambda item: item["distance_km"])
    results = results[:limit]
    _CACHE[cache_key] = (time.monotonic(), results)
    return list(results)
