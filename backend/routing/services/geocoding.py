"""Place search with Photon (OpenStreetMap data, free, no key)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from .http import get_json

_LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float

    def as_dict(self) -> dict:
        return {"label": self.label, "lat": self.lat, "lon": self.lon}


def parse_latlon(text: str) -> Place | None:
    """Accept 'lat, lon' typed directly."""
    m = _LATLON.match(text)
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return Place(f"{lat:.5f}, {lon:.5f}", lat, lon)
    return None


def photon_label(props: dict) -> str:
    name = props.get("name") or ""
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    parts = [
        name or street,
        props.get("city") if props.get("city") != name else None,
        props.get("state"),
        props.get("country"),
    ]
    seen: list[str] = []
    for p in parts:
        if p and p not in seen:
            seen.append(p)
    return ", ".join(seen)


class PhotonGeocoder:
    def __init__(self) -> None:
        self.url = settings.PHOTON_URL

    def search(self, text: str, limit: int = 6) -> list[Place]:
        text = text.strip()
        if not text:
            return []
        direct = parse_latlon(text)
        if direct:
            return [direct]
        key = f"geo:{limit}:{text.lower()}"
        hit = cache.get(key)
        if hit is not None:
            return hit
        data = get_json("Photon", self.url, {"q": text, "limit": limit, "lang": "en"})
        places: list[Place] = []
        for feat in (data or {}).get("features", []):
            lon, lat = feat["geometry"]["coordinates"][:2]
            label = photon_label(feat.get("properties", {}))
            # Photon often lists a city and its county or district under the
            # same name; two identical suggestions only confuse.
            if label and all(p.label != label for p in places):
                places.append(Place(label, float(lat), float(lon)))
        cache.set(key, places, 24 * 3600)
        return places
