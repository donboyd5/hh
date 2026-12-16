import pandas as pd

from hh.analytics.timing import best_weekday, timing_by_weekday


def test_timing_by_weekday_and_best():
    df = pd.DataFrame(
        {
            "registration_id": ["R1", "R2", "R3"],
            "event_majorcat": ["performance", "performance", "class"],
            "event_minorcat": ["theater", "music", "other"],
            # 2024-01-06=Sat, 2024-01-07=Sun, 2024-01-05=Fri
            "starts_on": pd.to_datetime(["2024-01-06", "2024-01-07", "2024-01-05"]),
            "amount": [10.0, 20.0, 30.0],
        }
    )
    perf = timing_by_weekday(df, category="performance")
    assert set(perf["weekday"]) == {"Saturday", "Sunday"}
    weekday, revenue = best_weekday(df, category="performance", metric="revenue")
    assert weekday == "Sunday" and revenue == 20.0
    # minor filter
    music = timing_by_weekday(df, category="performance", minor="music")
    assert set(music["weekday"]) == {"Sunday"}


def test_donors_by_band():
    from hh.analytics.donors import donors_by_band

    accounts_geo = pd.DataFrame(
        {
            "account_id": ["A1", "A2", "A3", "36805"],
            "household_id": ["H1", "H2", None, None],
            "distance_band": ["<= 1 mi", "> 20 mi", "<= 10 mi", "<= 1 mi"],
            "geo_precision": ["street", "street", "centroid", "street"],
            "deceased": [False, False, False, False],
            "do_not_contact": [False, False, False, False],
        }
    )
    donations = pd.DataFrame(
        {
            "account_id": ["A1", "A1", "A2", "A3", "36805"],
            "account_type": ["Individual"] * 5,
            "donation_type": ["DONATION"] * 5,
            "donation_status": ["SUCCEEDED"] * 5,
            "donation_amount": [100.0, 50.0, 200.0, 75.0, 999.0],
            "donation_id": ["d1", "d2", "d3", "d4", "d5"],
            "household_id": ["H1", "H1", "H2", None, None],
        }
    )
    out = donors_by_band(accounts_geo, donations).set_index("distance_band")
    assert out.loc["<= 1 mi", "total_donations"] == 150.0  # A1 only; junk 36805 excluded
    assert out.loc["<= 10 mi", "total_donations"] == 75.0
    assert out.loc["> 20 mi", "total_donations"] == 200.0
    assert out.loc["<= 1 mi", "donor_households"] == 1


def test_enrich_registrations_adds_band_and_weekday():
    from hh.analytics.registrations_enriched import enrich_registrations

    reg = pd.DataFrame(
        {
            "registration_id": ["R1"],
            "account_id": ["A1"],
            "starts_on": pd.to_datetime(["2024-01-06"]),  # Saturday
        }
    )
    ag = pd.DataFrame(
        {
            "account_id": ["A1"],
            "distance_band": ["<= 1 mi"],
            "geo_precision": ["street"],
        }
    )
    out = enrich_registrations(reg, ag)
    assert str(out["distance_band"].iloc[0]) == "<= 1 mi"
    assert str(out["weekday"].iloc[0]) == "Saturday"


def test_household_summary_flags_and_counts():
    from hh.analytics.households import household_summary

    ag = pd.DataFrame(
        {
            "id": ["H1", "H1", "A2"],
            "account_id": ["A1", "A1b", "A2"],
            "name": ["X", "X", "Y"],
            "group": ["household", "household", "account"],
            "distance_band": ["<= 1 mi", "<= 1 mi", "> 20 mi"],
            "geo_precision": ["street", "street", "street"],
            "city": ["c", "c", "d"],
            "state_province": ["NY", "NY", "NY"],
            "zip_code": ["1", "1", "2"],
        }
    )
    don = pd.DataFrame(
        {
            "id": ["H1", "A2"],
            "account_id": ["A1", "A2"],
            "account_type": ["Individual", "Individual"],
            "donation_type": ["DONATION", "DONATION"],
            "donation_status": ["SUCCEEDED", "SUCCEEDED"],
            "donation_amount": [100.0, 50.0],
            "donation_id": ["d1", "d2"],
            "donation_date": pd.to_datetime(["2024-01-01", "2024-02-01"]),
        }
    )
    reg = pd.DataFrame(
        {
            "id": ["H1", "A2"],
            "account_id": ["A1", "A2"],
            "registration_id": ["r1", "r2"],
            "event_majorcat": ["class", "performance"],
            "event_minorcat": ["other", "theater"],
        }
    )
    h = household_summary(ag, don, reg).set_index("id")
    assert h.loc["H1", "total_donations"] == 100.0
    assert h.loc["H1", "n_class"] == 1
    assert bool(h.loc["H1", "is_donor"]) and bool(h.loc["H1", "is_class_taker"])
    assert h.loc["A2", "n_perf_theater"] == 1
    assert bool(h.loc["A2", "is_patron"])


def test_theater_productions_mapping_and_runs():
    from hh.analytics.productions import (
        count_succeeded_attendees,
        full_weekend_runs,
        is_excluded,
        match_production,
        production_performances,
        time_slot,
    )

    assert match_production("Theater: Ondine - Friday, November 15") == "Ondine"
    assert match_production("Fun Home - Saturday, February 4 at 7:30 pm") == "Fun Home"
    assert match_production("Some Brand New Show") is None
    # 2026 titles, as Neon spells them
    assert match_production(
        "Hadestown - Teen Edition Theater Performance - Friday, July 24th, 2026 at 7:00pm*SOLD OUT*"
    ) == "Hadestown: Teen Edition (youth)"
    assert match_production(
        "Once Upon A Mattress - Youth Edition Theater Performance - August , 1st, 2026 at 7:00pm"
    ) == "Once Upon a Mattress (youth)"
    assert match_production(
        "The Last Orchid Farm in Cuba - Saturday, August 22, 2026 at 7pm"
    ) == "The Last Orchid Farm in Cuba"
    assert match_production("Sylvia by A.R. Gurney Friday, October 2nd, 2026 at 7:30pm") == "Sylvia"
    assert is_excluded("The Mystery of Edwin Drood - Sat.Nov.25.7:30pm - Cancelled")
    assert is_excluded("The Mystery of Edwin Drood - Tues. Nov 21 at 10am")
    assert not is_excluded("The Mystery of Edwin Drood - Sun.Nov.26.2pm")
    assert time_slot("Fun Home - Saturday, February 4 - 2:00 pm Matinee") == "matinee"
    assert time_slot("Fun Home - Saturday, February 4 at 7:30 pm") == "evening"

    tickets = [
        {"attendees": [{"registrationStatus": "SUCCEEDED"}, {"registrationStatus": "CANCELED"}]},
        {"attendees": None},
    ]
    assert count_succeeded_attendees(tickets) == 1
    assert count_succeeded_attendees(None) == 0

    # Two Whispering Bones nights a year apart split into separate runs; only the run
    # covering Fri+Sat+Sun qualifies as a full-weekend run.
    def reg(rid, eid, name, date):
        return {
            "registration_id": rid,
            "swept_event_id": eid,
            "event_name": name,
            "starts_on": pd.Timestamp(date),
            "event_majorcat": "performance",
            "event_minorcat": "theater",
            "tickets": [{"attendees": [{"registrationStatus": "SUCCEEDED"}] * 2}],
        }

    regs = pd.DataFrame(
        [
            reg("r1", "e1", "Fun Home - Friday, February 3 at 7:30 pm", "2023-02-03"),
            reg("r2", "e2", "Fun Home - Saturday, February 4 at 7:30 pm", "2023-02-04"),
            reg("r3", "e3", "Fun Home - Sunday, February 5 - 2:00 pm Matinee", "2023-02-05"),
            reg("r4", "e4", "Whispering Bones - Saturday, October 27th at 7:30pm", "2018-10-27"),
            reg("r5", "e5", "Whispering Bones - Ghost Stories - Sat, October 26", "2024-10-26"),
            reg("r6", "e1", "Fun Home - Friday, February 3 at 7:30 pm", "2023-02-03"),
        ]
    )
    perf = production_performances(regs)
    assert set(perf["production_run"]) == {
        "Fun Home (2023)",
        "Whispering Bones (2018)",
        "Whispering Bones (2024)",
    }
    fri = perf[perf["starts_on"] == pd.Timestamp("2023-02-03")]
    assert fri["attendees"].iloc[0] == 4 and fri["registrations"].iloc[0] == 2

    fw = full_weekend_runs(perf)
    assert set(fw["production_run"]) == {"Fun Home (2023)"}


def test_weekend_day_comparison_separates_youth_shows():
    from hh.analytics.productions import (
        full_weekend_runs,
        production_performances,
        weekend_day_comparison,
    )

    def night(eid, name, date, n, youth):
        return {
            "registration_id": f"r{eid}",
            "swept_event_id": eid,
            "event_name": name,
            "starts_on": pd.Timestamp(date),
            "event_majorcat": "performance",
            "event_minorcat": "theater",
            "is_youth_program": youth,
            "tickets": [{"attendees": [{"registrationStatus": "SUCCEEDED"}] * n}],
        }

    youth = "Hadestown - Teen Edition Theater Performance - "
    regs = pd.DataFrame(
        [
            night("e1", "Fun Home - Friday", "2023-02-03", 20, False),
            night("e2", "Fun Home - Saturday", "2023-02-04", 30, False),
            night("e3", "Fun Home - Sunday", "2023-02-05", 60, False),
            night("e4", youth + "Friday", "2026-07-24", 100, True),
            night("e5", youth + "Saturday", "2026-07-25", 50, True),
            # one unflagged night must not split a youth run across the two views
            night("e6", youth + "Sunday", "2026-07-26", 80, False),
            # below the size floor: counted in the averages, not in the best-day tally
            night("e7", "Eurydice - Friday", "2025-10-03", 2, False),
            night("e8", "Eurydice - Saturday", "2025-10-04", 3, False),
            night("e9", "Eurydice - Sunday", "2025-10-05", 4, False),
        ]
    )
    c = weekend_day_comparison(full_weekend_runs(production_performances(regs)))
    assert c["runs"].to_dict() == {
        "All theater runs": 3, "Without youth shows": 2, "Youth shows only": 1
    }
    assert c.loc["Without youth shows", ["Friday", "Saturday", "Sunday"]].tolist() == [11, 16.5, 32]
    assert c.loc["Youth shows only", ["Friday", "Saturday", "Sunday"]].tolist() == [100, 50, 80]
    assert c["Sunday best"].tolist() == [1, 1, 0]
    assert c["runs compared"].tolist() == [2, 1, 1]

    # without the indicator column nothing is youth, and the empty view is dropped
    plain = production_performances(regs.drop(columns="is_youth_program"))
    assert not plain["is_youth"].any()
    assert "Youth shows only" not in weekend_day_comparison(plain).index


def test_opera_music_mapping():
    from hh.analytics.productions import (
        is_excluded,
        match_production,
        production_performances,
        unmatched_events,
    )

    assert match_production("Opera: Rigoletto - August 14 at 8pm") == "Rigoletto (opera)"
    assert match_production("Wayward Home - A Musical Folktale (Sat 2pm)") == (
        "Wayward Home - A Musical Folktale"
    )
    # one-off concerts are intentionally unmatched
    assert match_production("Music from Salem Concert: Baroque") is None
    # rehearsal-type opera events are excluded
    assert is_excluded("Opera: Rigoletto - August 12 at 8pm PWYW REHEARSAL")
    assert is_excluded("Opera: Dress Rehearsal Performance, Marriage of Figaro")
    assert is_excluded("Special Event: A Day at the Opera, August 15")

    def reg(rid, eid, name, cat, date):
        return {
            "registration_id": rid,
            "swept_event_id": eid,
            "event_name": name,
            "starts_on": pd.Timestamp(date),
            "event_majorcat": "performance",
            "event_minorcat": cat,
            "tickets": [{"attendees": [{"registrationStatus": "SUCCEEDED"}]}],
        }

    regs = pd.DataFrame(
        [
            reg("r1", "e1", "Opera: Rigoletto - August 14 at 8pm", "opera", "2015-08-14"),
            reg("r2", "e2", "Music from Salem Concert: Baroque", "music", "2014-01-04"),
        ]
    )
    perf = production_performances(regs, minorcats=("music", "opera"))
    assert set(perf["production_run"]) == {"Rigoletto (opera) (2015)"}
    assert unmatched_events(regs, ("music", "opera")) == ["Music from Salem Concert: Baroque"]


def _gifts(extra=None):
    """Succeeded individual gifts with the household rollup `id` (as clean_donations yields)."""
    base = pd.DataFrame(
        {
            "donation_id": ["g1", "g2", "g3", "g4", "g5"],
            "id": ["H1", "H1", "H2", "H2", "H3"],
            "account_id": ["A1", "A1", "A2", "A2", "A3"],
            "account_type": ["Individual"] * 5,
            "donation_type": ["DONATION"] * 5,
            "donation_status": ["SUCCEEDED"] * 5,
            "donation_amount": [50.0, 1200.0, 30.0, 30.0, 6000.0],
            "donation_date": pd.to_datetime(
                ["2023-05-01", "2024-06-01", "2023-07-01", "2024-07-01", "2023-09-01"]
            ),
        }
    )
    return pd.concat([base, extra], ignore_index=True) if extra is not None else base


def test_size_tier_boundaries():
    from hh.analytics.donors import TIER_LABELS, size_tier

    assert size_tier(0) == "<$100"
    assert size_tier(99.99) == "<$100"
    assert size_tier(100) == "$100–999"
    assert size_tier(999.99) == "$100–999"
    assert size_tier(1000) == "$1,000–4,999"
    assert size_tier(4999.99) == "$1,000–4,999"
    assert size_tier(5000) == "$5,000+"
    assert size_tier(1_000_000) == "$5,000+"
    # tier labels stay in display order
    assert TIER_LABELS == ["<$100", "$100–999", "$1,000–4,999", "$5,000+"]


def test_annual_gifts_and_reconciliation():
    from hh.analytics.donors import annual_gifts, succeeded_individual_gifts

    raw = _gifts()
    ag = annual_gifts(raw)
    # all 5 succeeded individual gifts survive, with an integer year column
    assert len(ag) == 5
    assert {"id", "year", "donation_amount"} <= set(ag.columns)
    # annual_gifts total reconciles with succeeded_individual_gifts total
    assert ag["donation_amount"].sum() == succeeded_individual_gifts(raw)["donation_amount"].sum()


def test_succeeded_gifts_keep_pledge_payments():
    """Regression: the filter literal once read PLEDG+B+GEPAYMENT (a phantom B), which
    silently dropped every pledge *payment* from donor analytics while still passing
    eq-style eyeballing. The fixture value is built by concatenation so a re-corrupted
    literal in either place fails this test instead of quietly matching itself."""
    from hh.analytics.donors import succeeded_individual_gifts

    pledge_payment = "PLEDGE" + "PAYMENT"  # Neon's actual donation_type value
    raw = _gifts(
        pd.DataFrame(
            {
                "donation_id": ["p1", "p2", "p3"],
                "id": ["H1", "H1", "H2"],
                "account_id": ["A1", "A1", "A2"],
                "account_type": ["Individual"] * 3,
                "donation_type": [pledge_payment, "PLEDGE", pledge_payment],
                "donation_status": ["SUCCEEDED"] * 3,
                "donation_amount": [2000.0, None, 100.0],
                "donation_date": pd.to_datetime(["2024-10-23", "2024-10-21", "2025-01-15"]),
            }
        )
    )
    out = succeeded_individual_gifts(raw)
    assert (out["donation_type"] == pledge_payment).sum() == 2  # payments survive
    assert (out["donation_type"] == "PLEDGE").sum() == 0  # pledge commitments never do
    assert out["donation_amount"].sum() == 50.0 + 1200.0 + 30.0 + 30.0 + 6000.0 + 2100.0


def test_donors_by_size_year():
    from hh.analytics.donors import TIER_LABELS, annual_gifts, donors_by_size_year

    out = donors_by_size_year(annual_gifts(_gifts()))
    # H1: 2023=$50 (<$100), 2024=$1200 ($1,000–4,999); H2: 2023=$30, 2024=$30 (both <$100);
    # H3: 2023=$6000 ($5,000+)
    row = out.set_index(["year", "tier"]).sort_index()
    assert row.loc[(2023, "<$100"), "donors"] == 2          # H1 + H2
    assert row.loc[(2023, "<$100"), "dollars"] == 80.0
    assert row.loc[(2023, "$5,000+"), "donors"] == 1        # H3
    assert row.loc[(2024, "$1,000–4,999"), "donors"] == 1   # H1
    assert row.loc[(2024, "$1,000–4,999"), "dollars"] == 1200.0
    # every tier label is a known one
    assert set(out["tier"]).issubset(set(TIER_LABELS))


def test_donors_above_threshold_by_year():
    from hh.analytics.donors import annual_gifts, donors_above_threshold_by_year

    big = donors_above_threshold_by_year(annual_gifts(_gifts()), min_amount=1000).set_index("year")
    assert big.loc[2023, "donors"] == 1   # H3 ($6000)
    assert big.loc[2024, "donors"] == 1   # H1 ($1200)
    assert 2022 not in big.index


def test_donor_retention():
    from hh.analytics.donors import annual_gifts, donor_retention

    ret = donor_retention(annual_gifts(_gifts())).set_index("year")
    # H1 active in both 2023 and 2024 -> retained; H2 active in both -> retained; H3 only 2023
    # so 2023 active=3, returned=2 -> 2/3
    assert ret.loc[2023, "active"] == 3
    assert ret.loc[2023, "returned_next_year"] == 2
    assert abs(ret.loc[2023, "retention"] - 2 / 3) < 1e-9
    # final year (2024) is dropped — no next year
    assert 2024 not in ret.index


def _ticket(*statuses):
    """A one-ticket registration payload with the given attendee statuses."""
    return [{"ticketId": None, "attendees": [
        {"attendeeId": i, "registrationStatus": s} for i, s in enumerate(statuses)
    ]}]


def test_attendance_by_fy_counts_people_and_dollars():
    from hh.analytics.attendance import attendance_by_fy

    regs = pd.DataFrame(
        {
            "event_majorcat": ["class", "class", "performance", "other", "community", "ERROR"],
            "starts_on": pd.to_datetime(
                # FY25 (Jul 2024 - Jun 2025) x3 + the ERROR row; FY26 (from Jul 2025) x2
                ["2024-09-01", "2025-03-01", "2024-11-01", "2025-08-01", "2025-07-01", "2024-10-01"]
            ),
            "amount": [100.0, 50.0, 60.0, 40.0, 20.0, 999.0],
            # headcount, not registration count: 2+1 attendees on the first class
            "tickets": [_ticket("SUCCEEDED", "SUCCEEDED"), _ticket("SUCCEEDED"),
                        _ticket("SUCCEEDED"), _ticket("SUCCEEDED"),
                        _ticket("REFUNDED"), _ticket("SUCCEEDED", "SUCCEEDED")],
        }
    )
    out = attendance_by_fy(regs)
    assert list(out.index) == [2025, 2026]
    fy25 = out.loc[2025]
    assert fy25["classes_att"] == 3  # 2 + 1 people
    assert fy25["classes_rev"] == 150.0
    assert fy25["performances_events_att"] == 1  # the performance event
    assert fy25["performances_events_rev"] == 60.0
    assert fy25["community_att"] == 0
    assert fy25["community_rev"] == 0.0
    assert fy25["total_att"] == 4
    assert fy25["total_rev"] == 210.0
    fy26 = out.loc[2026]
    assert fy26["performances_events_att"] == 1 and fy26["performances_events_rev"] == 40.0
    assert fy26["community_att"] == 0  # REFUNDED attendee is not a headcount...
    assert fy26["community_rev"] == 20.0  # ...but the gross dollar stays
    assert fy26["total_att"] == 1 and fy26["total_rev"] == 60.0


def test_annual_drive_by_year_window_vs_total():
    from hh.analytics.campaigns import annual_drive_by_year

    don = pd.DataFrame(
        {
            "id": ["H1"] * 6 + ["H2"] * 2 + ["H3"] * 2 + ["H4"] * 1,
            "campaign": [
                "Annual Fund Drive - 2025-2026",  # in window (Oct 1 boundary)
                "Annual Fund Drive - 2025-2026",  # in window (Jan 31 boundary)
                "Annual Fund Drive - 2025-2026",  # out (Feb 1)
                "Annual Fund Drive - 2025-2026",  # out (Sep 30 before mailing)
                "Annual Fund Drive - 2025-2026",  # not succeeded -> dropped
                "Annual Fund Drive - 2025-2026",  # company -> dropped
                "Annual Fund Drive - 2024-2025",  # prior drive, in window
                "Annual Fund Drive - 2024-2025",  # prior drive, out
                "Gala Event Donations",           # other campaign -> dropped
                "Annual Fund Drive - 2024-2025",  # pledge payment, in window
            ] + ["Annual Fund Drive - 2025-2026"],
            "donation_date": pd.to_datetime(
                ["2025-10-01", "2026-01-31", "2026-02-01", "2025-09-30",
                 "2025-12-01", "2025-12-02", "2024-12-01", "2025-03-01",
                 "2025-12-01", "2024-11-01", "2025-12-15"]
            ),
            "donation_amount": [100.0, 50.0, 5000.0, 500.0, 25.0, 10.0,
                                200.0, 300.0, 999.0, 40.0, 60.0],
            "donation_status": ["SUCCEEDED", "SUCCEEDED", "SUCCEEDED", "SUCCEEDED",
                                "FAILED",  # the not-succeeded row
                                "SUCCEEDED", "SUCCEEDED", "SUCCEEDED", "SUCCEEDED",
                                "SUCCEEDED", "FAILED"],
            "donation_type": ["DONATION"] * 9 + ["PLEDGEPAYMENT", "DONATION"],
            "account_type": ["Individual"] * 10 + ["Individual"],
        }
    )
    don.loc[5, "account_type"] = "Company"
    out = annual_drive_by_year(don)
    assert list(out.index) == [2025, 2026]
    d25 = out.loc[2025]
    assert d25["gifts"] == 3 and d25["households"] == 2  # H2 x2 + H3 pledge; gala dropped
    assert d25["oct_jan"] == 240.0 and d25["later"] == 300.0 and d25["total"] == 540.0
    d26 = out.loc[2026]
    assert d26["gifts"] == 4 and d26["households"] == 1  # both boundaries in; Feb/Sep out
    assert d26["oct_jan"] == 150.0 and d26["later"] == 5500.0 and d26["total"] == 5650.0
    assert d26["median_window_gift"] == 75.0 and d26["top_window_gift"] == 100.0
