"""How far attendees drive to an event, by drive-time band.

Counts are people (SUCCEEDED ticket attendees), each placed at the ticket buyer's address
because Neon rarely holds one for guests. Someone who came to two performances counts twice.
"""
from __future__ import annotations

import pandas as pd

from ..geo import drive_time as dt
from .productions import count_succeeded_attendees


def attendee_origins(
    regs: pd.DataFrame, accounts_geo: pd.DataFrame, bg: pd.DataFrame, pattern: str
) -> pd.DataFrame:
    """One row per registration with attendees, for events whose name matches ``pattern``.

    Columns: account_id, event_id, attendees, osrm_min, distance_miles (NaN = no known address).
    """
    r = regs[regs["event_name"].str.contains(pattern, case=False, regex=True, na=False)].copy()
    r["attendees"] = r["tickets"].apply(count_succeeded_attendees)
    r = r.loc[r["attendees"] > 0, ["account_id", "event_id", "attendees"]]
    geo = accounts_geo[["account_id", "lat", "lon", "distance_miles"]].drop_duplicates("account_id")
    r = r.merge(geo, on="account_id", how="left", validate="many_to_one")
    r["osrm_min"] = dt.nearest_osrm_minutes(r["lat"], r["lon"], bg)
    return r.drop(columns=["lat", "lon"])


def band_counts(origins: pd.DataFrame, adjustment: float = dt.ADJUSTMENT) -> pd.Series:
    """Attendees in each drive-time band; attendees with no known address are left out."""
    band = dt.drive_band(origins["osrm_min"], origins["distance_miles"], adjustment)
    return origins["attendees"].groupby(band, observed=False).sum().astype(int)
