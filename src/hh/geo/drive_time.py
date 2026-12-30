"""Approximate drive times to Hubbard Hall: population reach and attendee origins.

Built from public data: 2020 Census block-group centers of population, routed over
OpenStreetMap roads by the public OSRM server. Households are matched to their nearest block
group on this machine, so **no patron address or coordinate is ever sent to the router**.

Router minutes are multiplied by ``ADJUSTMENT`` because OSRM runs slow on these rural roads;
``ADJUSTMENT_RANGE`` shows how much that choice matters. See meta-docs/drive-time.md.
"""
from __future__ import annotations

import time

import httpx
import numpy as np
import pandas as pd

from .. import config, io
from .distance import haversine_vec

CENPOP_URL = (
    "https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG{fips}.txt"
)
STATES = {"36": "NY", "50": "VT", "25": "MA"}  # every state within an hour of Cambridge NY
OSRM_TABLE_URL = "https://router.project-osrm.org/table/v1/driving/"
OSRM_BATCH = 90  # the public server allows 100 points per request

VENUE = (43.0284, -73.3812)  # 25 E Main St, Cambridge NY
# 2020 Census count (POP100) for Cambridge village, GEOID 3611825, from the Census Bureau's
# TIGERweb tigerWMS_Census2020 service, layer 26 - the same census as the block groups
VILLAGE_POPULATION = 1_788
CUTOFFS = (15, 30, 45, 60)
BANDS = ("Under 15 min", "15-30 min", "30-45 min", "45-60 min", "Over 60 min", "Over 60 miles")
FAR_MILES = 60  # straight-line; beyond this buyers may be visitors or second-home owners
ROUTED_MILES = 65  # block groups routed; must exceed FAR_MILES so every nearer home has a match

ADJUSTMENT = 0.95
ADJUSTMENT_RANGE = (0.90, 1.00)

CACHE_FILE = "drive_time_block_groups.parquet"


def fetch_block_groups() -> pd.DataFrame:
    """Population and center of population for each block group within ROUTED_MILES."""
    frames = [
        pd.read_csv(CENPOP_URL.format(fips=fips), dtype=str, encoding="utf-8-sig")
        for fips in STATES
    ]
    raw = pd.concat(frames, ignore_index=True)
    bg = pd.DataFrame(
        {
            "geoid": raw["STATEFP"] + raw["COUNTYFP"] + raw["TRACTCE"] + raw["BLKGRPCE"],
            "population": raw["POPULATION"].astype(int),
            "lat": raw["LATITUDE"].astype(float),
            "lon": raw["LONGITUDE"].astype(float),
        }
    )
    miles = haversine_vec(bg["lat"], bg["lon"], *VENUE)
    return bg[miles <= ROUTED_MILES].reset_index(drop=True)


def osrm_minutes(points: list[tuple[float, float]]) -> list[float]:
    """Unadjusted OSRM minutes from the venue to each public (lat, lon) point."""
    minutes: list[float] = []
    for start in range(0, len(points), OSRM_BATCH):
        batch = [VENUE, *points[start : start + OSRM_BATCH]]
        coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in batch)
        for attempt in range(4):
            resp = httpx.get(OSRM_TABLE_URL + coords, params={"sources": "0"}, timeout=60)
            if resp.status_code == 200:
                break
            time.sleep(3 * (attempt + 1))
        resp.raise_for_status()
        seconds = resp.json()["durations"][0][1:]
        minutes += [np.nan if s is None else s / 60 for s in seconds]
        time.sleep(1.1)  # the public server asks for at most one request a second
    return minutes


def block_group_times(*, refresh: bool = False) -> pd.DataFrame:
    """Block groups with unadjusted ``osrm_min``; cached in data/90_cache after the first run."""
    path = config.layer_dir("cache") / CACHE_FILE
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    bg = fetch_block_groups()
    bg["osrm_min"] = osrm_minutes(list(zip(bg["lat"], bg["lon"], strict=True)))
    io.write_parquet(bg, "cache", CACHE_FILE)
    return bg


def population_within(bg: pd.DataFrame, adjustment: float = ADJUSTMENT) -> dict[int, int]:
    """Residents within each cutoff (cumulative)."""
    minutes = bg["osrm_min"] * adjustment
    return {c: int(bg.loc[minutes <= c, "population"].sum()) for c in CUTOFFS}


def nearest_osrm_minutes(lat: pd.Series, lon: pd.Series, bg: pd.DataFrame) -> np.ndarray:
    """Unadjusted minutes of the block group nearest each home (NaN if location unknown)."""
    out = np.full(len(lat), np.nan)
    for i, (la, lo) in enumerate(zip(lat, lon, strict=True)):
        if pd.notna(la) and pd.notna(lo):
            nearest = np.argmin(haversine_vec(bg["lat"].to_numpy(), bg["lon"].to_numpy(), la, lo))
            out[i] = bg["osrm_min"].iloc[nearest]
    return out


def drive_band(osrm_min, miles, adjustment: float = ADJUSTMENT) -> pd.Categorical:
    """Ordered drive-time band; homes over FAR_MILES away get their own band."""
    minutes = np.asarray(osrm_min, dtype=float) * adjustment
    miles = np.asarray(miles, dtype=float)
    known = ~np.isnan(minutes) & ~np.isnan(miles)
    codes = np.searchsorted(CUTOFFS, minutes, side="left")  # exactly 15 min counts as within 15
    codes = np.where(miles > FAR_MILES, len(BANDS) - 1, codes)
    return pd.Categorical.from_codes(np.where(known, codes, -1), categories=BANDS, ordered=True)
