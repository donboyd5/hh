import pandas as pd
import pytest

from hh.geo import resolve


@pytest.fixture
def fake_geocoder(monkeypatch):
    """Offline geocoder: any address containing 'Main' resolves; nothing else does."""

    def geocode(onelines, **kwargs):
        return {a: (43.0, -73.4) for a in onelines if isinstance(a, str) and "Main" in a}

    monkeypatch.setattr(resolve, "geocode_onelines", geocode)


def _accounts(rows):
    cols = ["account_id", "household_id", "address_line1", "city", "state_province", "zip_code"]
    return pd.DataFrame(rows, columns=cols)


# Neon exports missing fields as "" (the case that caused the bug), so blank streets are too
@pytest.mark.parametrize("blank", ["", "  ", None])
def test_blank_zip_is_unmapped_not_centroid(fake_geocoder, blank):
    # a street address with no ZIP geocodes, but must not become a "centroid" for no-ZIP accounts
    out = resolve.geocode_accounts(
        _accounts(
            [
                ("1", None, "1 Main St", "Cambridge", "NY", blank),
                ("2", None, blank, blank, blank, blank),
            ]
        )
    ).set_index("account_id")
    assert out.at["1", "geo_precision"] == "street"
    assert out.at["2", "geo_precision"] == "unmapped"
    assert pd.isna(out.at["2", "lat"])


def test_real_zip_still_gets_centroid(fake_geocoder):
    out = resolve.geocode_accounts(
        _accounts(
            [
                ("1", None, "1 Main St", "Cambridge", "NY", "12816"),
                ("2", None, "PO Box 5", "Cambridge", "NY", "12816"),
            ]
        )
    ).set_index("account_id")
    assert out.at["2", "geo_precision"] == "centroid"
    assert out.at["2", "lat"] == 43.0
