import numpy as np
import pandas as pd

from hh.analytics.attendee_origins import attendee_origins, band_counts, class_registrations
from hh.geo import drive_time as dt

BG = pd.DataFrame(
    {
        "population": [100, 200, 400],
        "lat": [43.03, 43.09, 42.65],
        "lon": [-73.38, -73.50, -73.76],
        "osrm_min": [2.0, 16.0, 65.0],
    }
)


def test_population_is_cumulative_and_adjusted():
    assert dt.population_within(BG, 1.0) == {15: 100, 30: 300, 45: 300, 60: 300}
    # 10% faster pulls the 16-minute group inside 15 and the 65-minute group inside 60
    assert dt.population_within(BG, 0.9) == {15: 300, 30: 300, 45: 300, 60: 700}


def test_drive_band_boundaries_far_and_unknown():
    band = dt.drive_band([15, 15.1, 45, 61, 90, np.nan], [5, 5, 20, 40, 200, np.nan], 1.0)
    assert list(band[:5]) == [
        "Under 15 min", "15-30 min", "30-45 min", "Over 60 min", "Over 60 miles",
    ]
    assert pd.isna(band[5])


def test_routed_area_covers_every_home_not_called_far():
    assert dt.ROUTED_MILES > dt.FAR_MILES


def _tickets(n_ok, n_canceled=0):
    status = ["SUCCEEDED"] * n_ok + ["CANCELED"] * n_canceled
    return [{"attendees": [{"registrationStatus": s} for s in status]}]


def test_attendees_counted_at_buyer_address_and_unknowns_left_out():
    regs = pd.DataFrame(
        {
            "event_id": ["e1", "e1", "e1", "e2"],
            "event_name": ["Big Show - Friday"] * 3 + ["Other"],
            "account_id": ["near", "albany", "nowhere", "near"],
            "tickets": [_tickets(2, 1), _tickets(3), _tickets(4), _tickets(9)],
        }
    )
    accounts = pd.DataFrame(
        {
            "account_id": ["near", "albany", "nowhere"],
            "lat": [43.031, 42.651, np.nan],
            "lon": [-73.381, -73.761, np.nan],
            "distance_miles": [0.2, 32.0, np.nan],
        }
    )
    origins = attendee_origins(regs, accounts, BG, "big show")
    assert origins["attendees"].sum() == 9
    counts = band_counts(origins, 1.0)
    assert counts["Under 15 min"] == 2
    assert counts["Over 60 min"] == 3
    assert counts.sum() == 5  # the 4 with no known address are not in any band


def test_class_registrations_keep_one_year_and_drop_showcases():
    regs = pd.DataFrame(
        {
            "event_name": [
                "Tap 1", "Tap 1", "Honk JR - Youth Theatre Performance - Friday",
                "Bollywood Dance for Performance (Ages 16+)", "Big Show",
            ],
            "event_majorcat": ["class", "class", "class", "class", "performance"],
            "starts_on": pd.to_datetime(
                ["2025-07-01", "2025-06-30", "2025-08-01", "2026-02-02", "2025-09-01"]
            ),
        }
    )
    assert list(class_registrations(regs, 2026).index) == [0, 3]
