"""Write the drive-time report for the capital grant proposal (HTML, for import to Google Docs).

Run after scripts/build.py. Every figure in the text is computed here, none is typed. The first
run downloads Census block groups and routes them (about a minute); later runs use the cache.
Method and caveats: meta-docs/drive-time.md. Output holds aggregates only.
"""
from __future__ import annotations

from datetime import date

from hh import config, io
from hh.analytics.attendee_origins import attendee_origins, band_counts, class_registrations
from hh.geo import drive_time as dt

# the en dash keeps out the preview concert, which was performed in Williamstown
SUNDAY = r"sunday in the park with george –"
LOCAL = r"locally sourced live"
CLASS_FY = 2026  # July 2025 - June 2026, the year of both events
OUTPUT = "drive-time-report.html"


def rounded(n: int) -> str:
    """Round to one digit, or two from 100,000 up, where one digit would distort the figure."""
    digits = 2 if n >= 100_000 else 1
    return f"{round(n, digits - len(str(n))):,}"


def share(n: int, total: int) -> str:
    """Whole percent, but never "0%" for a band that has people in it."""
    return "&lt;1%" if 0 < n / total < 0.005 else f"{n / total:.0%}"


def event_stats(origins) -> dict:
    """Band counts and headline shares; shares are of attendees with a known address."""
    counts = band_counts(origins)
    known = int(counts.sum())
    far = int(counts["Over 60 miles"])
    over45 = int(counts[["45-60 min", "Over 60 min", "Over 60 miles"]].sum())
    alt = [band_counts(origins, f) for f in dt.ADJUSTMENT_RANGE]
    # same share counting each buyer once, so repeat visits and big parties carry no extra weight
    buyers = origins[origins["osrm_min"].notna()].drop_duplicates("account_id")
    buyer_counts = band_counts(buyers.assign(attendees=1))
    return {
        "counts": counts,
        "known": known,
        "total": int(origins["attendees"].sum()),
        "buyers": len(buyers),
        "buyers_over45": int(buyer_counts.iloc[3:].sum()),
        "within30": int(counts[["Under 15 min", "15-30 min"]].sum()) / known,
        "over45": over45 / known,
        "over45_near": (over45 - far) / (known - far),
        "over45_range": sorted(c.iloc[3:].sum() / known for c in alt),
    }


def table(header: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th align='left'><b>{h}</b></th>" for h in header)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table border='1' cellpadding='5'><tr>{head}</tr>{body}</table>"


def report_html(
    population: dict, pop_low: dict, pop_high: dict, sun: dict, loc: dict, cls: dict
) -> str:
    pop_rows = [
        [f"{c} minutes", f"about {rounded(population[c])}", f"{population[c]:,}",
         f"{pop_low[c]:,} to {pop_high[c]:,}"]
        for c in dt.CUTOFFS
    ]
    groups = (sun, loc, cls)
    band_rows = [
        [b, *(c for g in groups for c in (f"{g['counts'][b]}",
                                          share(g["counts"][b], g["known"])))]
        for b in dt.BANDS
    ]
    band_rows.append(["<b>Known address</b>",
                      *(c for g in groups for c in (f"<b>{g['known']}</b>", "100%"))])
    band_rows.append(["No known address",
                      *(c for g in groups for c in (f"{g['total'] - g['known']}", ""))])
    lo, hi = sun["over45_range"]
    return f"""<html><head><meta charset="utf-8"></head><body>
<h1>How far people drive to Hubbard Hall</h1>
<p>Prepared for the capital grant proposal, {date.today():%B %-d, %Y}. All figures are
approximate.</p>
<p><b>The village of Cambridge, home of Hubbard Hall, has {dt.VILLAGE_POPULATION:,} residents</b>
(2020 Census).</p>

<h2>Sentences you can use</h2>
<ul>
<li>About {rounded(population[30])} people live within a 30-minute drive of Hubbard Hall, about
{rounded(population[45])} within 45 minutes, and about {rounded(population[60])} within an
hour.</li>
<li>Our June 2026 production of <i>Sunday in the Park with George</i> drew from well beyond
Cambridge: about {sun['over45']:.0%} of attendees with known addresses live more than a 45-minute
drive away.</li>
<li>By comparison, about {loc['over45']:.0%} of attendees at <i>Locally Sourced Live</i>, a
March 2026 evening of regional music, live that far away, and {loc['within30']:.0%} live within 30
minutes. For <i>Sunday in the Park</i>, {sun['within30']:.0%} live within 30 minutes.</li>
<li>Our classes serve mainly nearby residents: {cls['within30']:.0%} of 2025-26 class enrollments
with known addresses come from within a 30-minute drive, and about {cls['over45']:.0%} from more
than 45 minutes away.</li>
</ul>

<h2>Population within a drive of Hubbard Hall</h2>
{table(["Drive time", "Use this", "Estimate", "Plausible range"], pop_rows)}
<p>Each row includes the rows above it. The 45- and 60-minute figures are the least certain
because Saratoga Springs, Troy, Albany and Schenectady lie near those cutoffs. Counts are
residents of all ages in the 2020 Census.</p>

<h2>Where attendees live</h2>
{table(["Drive time", "Sunday in the Park", "Share", "Locally Sourced Live", "Share",
        "Classes, 2025-26", "Share"], band_rows)}
<p>Counts are people. <i>Sunday in the Park</i> covers all six performances at Hubbard Hall, June
19-28, 2026; <i>Locally Sourced Live</i> was one evening, March 28, 2026.
Classes are enrollments in classes and camps from July 2025 through June 2026, so someone who took
three classes counts three times. Audiences at the youth theater showcases are not included.</p>

<h2>Before you quote these</h2>
<ul>
<li><b>Say "live," not "drove."</b> We know addresses, not trips. The
{sun['counts']['Over 60 miles']} <i>Sunday</i> attendees from over 60 miles away may have been
visiting or have second homes nearby. Without them, {sun['over45_near']:.0%} of <i>Sunday</i>
attendees live more than 45 minutes away.</li>
<li><b>Some addresses are missing.</b> We have them for {sun['known']} of {sun['total']}
<i>Sunday</i> attendees ({sun['known'] / sun['total']:.0%}), {loc['known']} of {loc['total']}
at <i>Locally Sourced Live</i> ({loc['known'] / loc['total']:.0%}), and {cls['known']} of
{cls['total']} class enrollments ({cls['known'] / cls['total']:.0%}).</li>
<li><b>Whole parties are counted at the ticket buyer's address.</b> The counts rest on
{sun['buyers']} buyers for <i>Sunday</i> and {loc['buyers']} for <i>Locally Sourced Live</i>, and
someone who came to two performances counts twice. Counting each buyer once,
{sun['buyers_over45'] / sun['buyers']:.0%} of <i>Sunday</i> buyers live more than 45 minutes away
({sun['buyers_over45']} of {sun['buyers']}), against {loc['buyers_over45'] / loc['buyers']:.0%} for
<i>Locally Sourced Live</i> ({loc['buyers_over45']} of {loc['buyers']}) and
{cls['buyers_over45'] / cls['buyers']:.0%} for classes ({cls['buyers_over45']} of
{cls['buyers']}).</li>
<li><b>The two performance columns are single productions,</b> not all theater and all music. The
classes column is a full year.</li>
</ul>

<h2>How we did it</h2>
<ul>
<li><b>Population:</b> 2020 Census counts for {{n_bg}} block groups (neighborhoods of typically
600 to 2,000 people) in New York, Vermont and Massachusetts, each placed at its center of
population.</li>
<li><b>Drive times:</b> OpenStreetMap roads, using the public OSRM routing service, without
traffic. We cut its times by {1 - dt.ADJUSTMENT:.0%} because they seem slow to people who
know these roads and a second routing service averaged about 6% faster. The plausible range runs
from no cut to a {1 - dt.ADJUSTMENT_RANGE[0]:.0%} cut. Over that range,
<i>Sunday</i>'s share beyond 45 minutes runs from {lo:.0%} to {hi:.0%}.</li>
<li><b>Attendees:</b> ticket records from Neon, Hubbard Hall's ticketing and donor system. Each
address takes the drive time of its nearest block group. No attendee address was sent to the
routing service.</li>
<li><b>To reproduce:</b> run scripts/drive_time_report.py in the hh project; meta-docs/drive-time.md
has the full method.</li>
</ul>
</body></html>
"""


def main() -> None:
    bg = dt.block_group_times()
    regs = io.read_parquet("processed", "registrations_enriched.parquet")
    accounts = io.read_parquet("processed", "accounts_geocoded.parquet")
    # a "centroid" placement with no ZIP is a made-up location (fixed in hh.geo.resolve, PR #66)
    blank_zip = accounts["zip_code"].fillna("").str.strip().eq("")
    if (accounts["geo_precision"].eq("centroid") & blank_zip).any():
        raise SystemExit("accounts_geocoded.parquet has made-up locations: rerun scripts/build.py")

    fast, slow = dt.ADJUSTMENT_RANGE
    html = report_html(
        dt.population_within(bg),
        dt.population_within(bg, slow),
        dt.population_within(bg, fast),
        event_stats(attendee_origins(regs, accounts, bg, SUNDAY)),
        event_stats(attendee_origins(regs, accounts, bg, LOCAL)),
        event_stats(attendee_origins(class_registrations(regs, CLASS_FY), accounts, bg)),
    ).replace("{n_bg}", f"{len(bg):,}")
    path = config.layer_dir("processed") / OUTPUT
    path.write_text(html, encoding="utf-8")
    print(f"saved: {path}")


if __name__ == "__main__":
    main()
