# Drive times to Hubbard Hall - method

*Supports the drive-time report for the capital grant proposal (December 2026). Rebuild with
`python scripts/drive_time_report.py` after `scripts/build.py`; it writes
`data/20_processed/drive-time-report.html`. Rough by design: quote round numbers.*

## Population within 15, 30, 45 and 60 minutes

1. **People.** 2020 Census centers of population for block groups in NY, VT and MA
   (`www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/`), kept if within 65 straight-line
   miles of the hall: 1,472 block groups. Finer than ZIP codes, and just as easy to get.
2. **Minutes.** The public OSRM server (`router.project-osrm.org`) gives the driving time from the
   hall to each center over OpenStreetMap roads, without traffic. Results are cached in
   `data/90_cache/drive_time_block_groups.parquet`; use `block_group_times(refresh=True)` to redo.
3. **Adjustment.** OSRM minutes are multiplied by 0.95 (`ADJUSTMENT`). See below.
4. **Count.** A block group's whole population counts as inside a cutoff if its center is.

The village of Cambridge figure (1,788) is the 2020 Census count for GEOID 3611825, from the
Census Bureau's TIGERweb service. Some websites show 1,809 to 1,820; those are the Bureau's later
estimates bases, not the census count. The July 2025 estimate is 1,815.

| Minutes | Unadjusted | **At 0.95 (used)** | At 0.90 |
|---|---:|---:|---:|
| 15 | 5,076 | **5,076** | 6,710 |
| 30 | 33,760 | **39,690** | 48,630 |
| 45 | 126,321 | **154,729** | 206,914 |
| 60 | 474,444 | **540,598** | 624,631 |

## Why 0.95

This is a judgment, not a fitted value. Don, who knows these drives, said the unadjusted times
seem slow. Minutes from the hall:

| To | OSRM | OSRM x 0.95 | Valhalla | Hubbard Hall directions page |
|---|---:|---:|---:|---:|
| Greenwich NY | 14 | 13 | 13 | |
| Bennington VT | 33 | 31 | 31 | |
| Saratoga Springs NY | 42 | 40 | 41 | 45 |
| Manchester VT | 43 | 41 | 39 | 35 |
| Williamstown MA | 48 | 46 | 43 | about 60 |
| Glens Falls NY | 53 | 50 | 47 | |
| Troy NY | 56 | 53 | 55 | |
| Albany NY | 65 | 62 | 63 | about 60 |

The evidence is mixed. Valhalla, a second OpenStreetMap router, averages about 6% faster than
OSRM over 13 towns. The directions page (<https://hubbardhall.org/visit/directions/>) is faster
for Manchester and Albany but slower for Saratoga and Williamstown. The first
versions of the report used 0.90; Don chose 0.95 (2026-12-30), which is close to Valhalla's average.
The reported range runs from 0.90 to no adjustment.

## Where attendees live

- **People, not orders:** SUCCEEDED attendees on each Neon registration, placed at the ticket
  buyer's address. Someone who came to two performances counts twice.
- **Drive time:** that of the block group whose center is nearest the home. The matching runs
  locally: **no patron address or coordinate is sent to the routing service.**
- **Unknown addresses** (including the cash-drawer account) are left out of the percentages and
  reported separately.
- **Over 60 straight-line miles** is its own band. Those buyers may be visitors or have second
  homes nearby.
- **Events:** the six *Sunday in the Park with George* performances at the hall in June 2026, not
  the preview concert in Williamstown; and *Locally Sourced Live*, March 28, 2026.
- **Classes:** enrollments in every class and camp that started in FY26 (July 2025 - June 2026).
  Someone who took three classes counts three times. The youth-theatre showcases are left out:
  Neon files them as classes, but their tickets are audience seats. Classes recorded with
  payments but no attendees add nothing, so the total is slightly low.

## Limits

- Addresses show where buyers live, not the trip they made.
- *Locally Sourced Live* was one evening, so its shares beyond 30 minutes rest on a few buyers.
- Two events do not stand for all theater and all music.
- The routing service ignores traffic and winter roads.
