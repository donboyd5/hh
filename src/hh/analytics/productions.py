"""Map performance events to productions and analyze day-of-run attendance.

Each Neon event is a single performance (one title + date + time). This module groups those
events into productions via a manually curated title-pattern list, splits a title's
performances into runs (a new run starts after a gap of more than RUN_GAP_DAYS), and counts
true headcount: ticket attendees with registrationStatus SUCCEEDED (a registration averages
about two attendees, so registration counts understate headcount).

Coverage differs by category: the theater pattern list is exhaustive (every theater event with
registrations matches a pattern or an exclusion; ``tests/test_r_validation.py`` checks this on
the latest pull, so new titles must be added each season), while music/opera patterns cover only the titles that had
multiple performances — one-off concerts are left unmatched and dropped, since they cannot form
a multi-day run. Use ``unmatched_events`` to audit what a category drops.

Events that were not real public performances are excluded before mapping: canceled or moved
dates, test events, open/dress/pay-what-you-will rehearsals, online productions, and weekday
10am school shows.
"""
from __future__ import annotations

import re

import pandas as pd

RUN_GAP_DAYS = 45

# Events that never happened as scheduled or are not regular public performances.
EXCLUDE_PATTERNS = [
    r"TO BE DELETED",
    r"Test Group tickets",
    r"cancel+ed",  # CANCELLED / Cancelled / CANCELED
    r"NOW IN OCTOBER",  # May 2020 dates moved to October
    r"Online Production",
    r"Open Rehearsal",
    r"at 10am",  # weekday school-time shows (Edwin Drood)
    r"Dress Rehearsal",  # opera dress-rehearsal performances
    r"PWYW",  # pay-what-you-will rehearsal nights
    r"A Day at the Opera",  # day-long special event, not a performance
]

# Manually curated: every theater performance event name matches exactly one production title.
# Recurring titles (Winter Carnival, Whispering Bones, Bread & Puppet) are split into runs by
# performance-date gaps, not by pattern.
PRODUCTION_PATTERNS = [
    (r"Theater: Ondine", "Ondine"),
    (r"Theater: Parallel Lives", "Parallel Lives"),
    (r"Theater: King Lear", "King Lear"),
    (r"Theater: Of Mice and Men", "Of Mice and Men"),
    (r"25th Annual Putnam County Spelling Bee", "The 25th Annual Putnam County Spelling Bee"),
    (r"Winter Carnival of New Work", "Winter Carnival of New Work"),
    (r"Theater: Tartuffe", "Tartuffe"),
    (r"Theater: An Iliad", "An Iliad"),
    (r"Love's Labour's Lost", "Love's Labour's Lost"),
    (r"Really Rosie", "Really Rosie"),
    (r"The Year of Magical Thinking", "The Year of Magical Thinking"),
    (r"Hubbard Hall Hits", "Hubbard Hall Hits!"),
    (r"Travels With a Masked Man", "Travels With a Masked Man"),
    (r"The Crucible", "The Crucible"),
    (r"^Othello", "Othello"),
    (r"Peter and the Starcatcher", "Peter and the Starcatcher"),
    (r"My Journey to the Center of the Earth", "My Journey to the Center of the Earth"),
    (r"The Book Club Play", "The Book Club Play"),
    (r"The Glass Menagerie", "The Glass Menagerie"),
    (r"Whispering Bones", "Whispering Bones"),
    (r"The Mystery of Edwin Drood", "The Mystery of Edwin Drood"),
    (r"The Tarnation of Russell Colvin", "The Tarnation of Russell Colvin"),
    (r"The Velocity of Autumn", "The Velocity of Autumn"),
    (r"Neo-Futurists", "The New York Neo-Futurists"),
    (r"A Walk in the Woods", "A Walk in the Woods"),
    (r"I Am My Own Wife", "I Am My Own Wife"),
    (r"A Box Of Monkeys", "A Box of Monkeys"),
    (r"HAMLET performed by The Will Kempe Players", "Hamlet (Will Kempe's Players)"),
    (r"Faith Healer", "Faith Healer"),
    (r"Stupid F\*%king Bird", "Stupid F*%king Bird"),
    (r"The Susan B\. Anthony Project", "The Susan B. Anthony Project"),
    (r"All's Well That Ends Well", "All's Well That Ends Well"),
    (r"Much Ado About Nothing", "Much Ado About Nothing (Will Kempe's Players)"),
    (r"As You Like It", "As You Like It (Will Kempe's Players)"),
    (r"My Witch", "My Witch: The Margaret Hamilton Stories"),
    (r"The Wizard of Oz", "The Wizard of Oz (youth)"),
    (r"The Comedy of Errors", "The Comedy of Errors (Will Kempe's Players)"),
    (r"Titus Andronicus", "Titus Andronicus (Will Kempe's Players)"),
    (r"Grant's Ghost", "Grant's Ghost"),
    (r"Fun Home", "Fun Home"),
    (r"The Taming of the Shrew", "The Taming of the Shrew (Will Kempe's Players)"),
    (r"The Two Gentlemen of Verona", "The Two Gentlemen of Verona (Will Kempe's Players)"),
    (r"What The Constitution Means To Me", "What the Constitution Means to Me"),
    (r"Valley Song", "Valley Song"),
    (r"Bread & Puppet Theater", "Bread & Puppet Theater"),
    (r"Dancing at Lughnasa", "Dancing at Lughnasa"),
    (r"Starla & the Stone Angel", "Starla & the Stone Angel"),
    (r"Artists-in-Residence Sharing", "Artists-in-Residence Sharing"),
    (r"Eurydice", "Eurydice"),
    (r"Fefu and Her Friends", "Fefu and Her Friends"),
    (r"Sunday in The Park with George", "Sunday in the Park with George"),
    (r"^Hadestown - Teen Edition", "Hadestown: Teen Edition (youth)"),
    (r"^Once Upon A Mattress - Youth Edition", "Once Upon a Mattress (youth)"),
    (r"The Last Orchid Farm in Cuba", "The Last Orchid Farm in Cuba"),
    (r"^Sylvia by A\.R\. Gurney", "Sylvia"),
    # Opera (Hubbard Hall Opera Theater summer festivals and other staged opera).
    (r"Barber of Seville", "The Barber of Seville (opera)"),
    (r"Trial by Jury", "Trial by Jury (opera)"),
    (r"Marriage of Figaro", "The Marriage of Figaro (opera)"),
    (r"Gianni Schicchi", "Gianni Schicchi (opera)"),
    (r"Bizet's Carmen", "Carmen (opera, concert)"),
    (r"Purely Puccini", "Purely Puccini (opera)"),
    (r"Rigoletto", "Rigoletto (opera)"),
    (r"Old Maid and the Thief", "The Old Maid and the Thief (opera)"),
    (r"Madama Butterfly", "Madama Butterfly (opera)"),
    (r"La Pizza con Funghi", "La Pizza con Funghi (opera)"),
    (r"Elixir of Love", "The Elixir of Love (opera)"),
    (r"Falling and [Tt]he Rising", "The Falling and the Rising (opera)"),
    # Music titles with multiple performances (one-off concerts are intentionally unmatched).
    (r"Wayward Home", "Wayward Home - A Musical Folktale"),
    (r"Holly Jolly Holiday Cabaret", "A Holly Jolly Holiday Cabaret"),
    (r"Songs from High School Musical", "Cabaret: Songs from High School Musical"),
    (r"The Red Guitar", "John Sheldon's The Red Guitar"),
    (r"Autumn Gold", "Autumn Gold Cabaret"),
    (r"Spring Sing", "Youth Chorale Spring Sing"),
    (r"Moonlit Melodies", "Moonlit Melodies Cabaret"),
    (r"Music of Cole Porter", "HOT! The Music of Cole Porter (Seagle)"),
]


def _normalize(name: str) -> str:
    """Straighten typographic quotes/dashes so patterns match plain ASCII."""
    return (
        name.replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
    )


def is_excluded(event_name: str) -> bool:
    name = _normalize(str(event_name))
    return any(re.search(p, name, re.IGNORECASE) for p in EXCLUDE_PATTERNS)


def match_production(event_name: str) -> str | None:
    """First matching production title, or None if the name matches no pattern."""
    name = _normalize(str(event_name))
    for pattern, title in PRODUCTION_PATTERNS:
        if re.search(pattern, name, re.IGNORECASE):
            return title
    return None


def time_slot(event_name: str) -> str:
    """Classify a performance as matinee (2pm or 'matinee' in the name) or evening."""
    name = _normalize(str(event_name)).lower()
    if re.search(r"\b2(:00)?\s*pm|matinee", name):
        return "matinee"
    return "evening"


def count_succeeded_attendees(tickets) -> int:
    """Headcount for one registration: attendees with registrationStatus SUCCEEDED."""
    if tickets is None:
        return 0
    n = 0
    for ticket in tickets:
        attendees = ticket.get("attendees")
        if attendees is None:
            continue
        n += sum(1 for a in attendees if a.get("registrationStatus") == "SUCCEEDED")
    return n


def unmatched_events(regs: pd.DataFrame, minorcats: tuple[str, ...]) -> list[str]:
    """Event names in the given categories that are neither excluded nor mapped (thus dropped)."""
    d = regs[
        (regs["event_majorcat"] == "performance") & (regs["event_minorcat"].isin(minorcats))
    ]
    names = d["event_name"].drop_duplicates()
    return sorted(n for n in names if not is_excluded(n) and match_production(n) is None)


def production_performances(
    regs: pd.DataFrame, minorcats: tuple[str, ...] = ("theater",)
) -> pd.DataFrame:
    """One row per performance: production, run label, date, weekday, attendees.

    Input is the enriched registrations table; output aggregates registrations to the
    performance (event) level, drops excluded and unmatched events, and labels each performance
    with its production run ("<title> (<year of run's first performance>)"). ``is_youth`` is True
    for every performance of a run that Neon's titles mark as a youth program (the
    ``is_youth_program`` indicator; False throughout if the input lacks that column).
    """
    d = regs[
        (regs["event_majorcat"] == "performance") & (regs["event_minorcat"].isin(minorcats))
    ].copy()
    d = d[~d["event_name"].map(is_excluded)]
    d["production"] = d["event_name"].map(match_production)
    d = d.dropna(subset=["production"])
    d["attendees"] = d["tickets"].map(count_succeeded_attendees)
    if "is_youth_program" not in d.columns:
        d["is_youth_program"] = False

    perf = (
        d.groupby(["production", "swept_event_id", "event_name", "starts_on"])
        .agg(
            attendees=("attendees", "sum"),
            registrations=("registration_id", "count"),
            is_youth=("is_youth_program", "any"),
        )
        .reset_index()
        .sort_values(["production", "starts_on"])
    )
    perf["weekday"] = perf["starts_on"].dt.day_name()

    # Split each title's performances into runs at gaps > RUN_GAP_DAYS.
    gap = perf.groupby("production")["starts_on"].diff().dt.days
    new_run = (gap.isna() | (gap > RUN_GAP_DAYS)).astype(int)
    perf["run_seq"] = new_run.groupby(perf["production"]).cumsum()
    run_year = perf.groupby(["production", "run_seq"])["starts_on"].transform("min").dt.year
    perf["production_run"] = perf["production"] + " (" + run_year.astype(str) + ")"
    perf["is_youth"] = perf.groupby("production_run")["is_youth"].transform("any")
    return perf.sort_values("starts_on").reset_index(drop=True)


def full_weekend_runs(perf: pd.DataFrame) -> pd.DataFrame:
    """Performances of production runs that played all three of Friday, Saturday, Sunday."""
    days = perf.groupby("production_run")["weekday"].agg(set)
    qualifying = days[days.map(lambda s: {"Friday", "Saturday", "Sunday"} <= s)].index
    return perf[perf["production_run"].isin(qualifying)].copy()


WEEKEND_DAYS = ["Friday", "Saturday", "Sunday"]


def youth_views(perf: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The same performances with, without, and only youth shows.

    Youth shows draw a family audience whose day preferences may differ, so day-of-week results
    are reported with and without them.
    """
    return {
        "All theater runs": perf,
        "Without youth shows": perf[~perf["is_youth"]],
        "Youth shows only": perf[perf["is_youth"]],
    }


def weekend_day_comparison(perf: pd.DataFrame, min_attendees: int = 30) -> pd.DataFrame:
    """Friday/Saturday/Sunday attendees per performance, one row per youth view.

    Input is the output of ``full_weekend_runs``. "Best day" compares each run's own
    per-performance rates, over runs with at least ``min_attendees`` Friday-Sunday attendees
    (a handful of tickets says nothing about day preference).
    """
    rows = {}
    for label, view in youth_views(perf[perf["weekday"].isin(WEEKEND_DAYS)]).items():
        if view.empty:
            continue
        size = view.groupby("production_run")["attendees"].transform("sum")
        rates = (
            view[size >= min_attendees]
            .groupby(["production_run", "weekday"])["attendees"]
            .mean()
            .unstack()
        )
        rows[label] = {
            "runs": view["production_run"].nunique(),
            "performances": len(view),
            **view.groupby("weekday")["attendees"].mean().reindex(WEEKEND_DAYS).to_dict(),
            "Sunday best": int((rates.idxmax(axis=1) == "Sunday").sum()) if len(rates) else 0,
            "runs compared": len(rates),
        }
    return pd.DataFrame.from_dict(rows, orient="index")
