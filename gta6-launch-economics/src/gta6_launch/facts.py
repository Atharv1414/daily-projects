"""The fact register: every published number the analysis relies on, with its source and a reliability grade.

Grades
------
A  Official: a company filing or the company's own announcement.
B  Specialist measurement firm (Streams Charts, DE-CIX) quoted by named outlets.
C  Press report or estimate that the company has not confirmed.

Numbers the project *calculates* are never stored here; they come from the models and point back to these keys.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    key: str
    value: float
    unit: str
    what: str
    source: str
    url: str
    published: str
    grade: str


SEC_PR = "https://www.sec.gov/Archives/edgar/data/0000946581/000162828026075217/exhibit9918k.htm"
SEC_Q2 = "https://www.sec.gov/Archives/edgar/data/0000946581/000162828026072175/ttwo2q27earningsrelease.htm"
SEC_Q3_LY = "https://www.sec.gov/Archives/edgar/data/946581/000162828026005010/ttwo3q26earningsrelease.htm"
DEXERTO = (
    "https://www.dexerto.com/gta/gta-6-shatters-streaming-records-with-420m-hours-watched-as-burntpeanut-ishowspeed-"
    "dominate-3431545/"
)
IBT = "https://www.ibtimes.co.uk/gta-6-livestreaming-record-aishah-sofey-car-theft-1835379"
SC_DAY1 = "https://streamscharts.com/news/gta-6-day1-recap"
SC_PRE = "https://www.netinfluencer.com/gta-vi-tops-3-3m-twitch-viewers-in-early-launch-data-nearly-doubling-valorants-2020-record/"
DECIX = "https://itbrief.co.uk/story/gta-vi-pre-downloads-drive-record-internet-traffic"
DECIX_YEAR = (
    "https://www.de-cix.net/en/about-de-cix/media/press-releases/"
    "de-cix-global-data-traffic-volume-hits-record-breaking-79-exabytes-at-internet-exchanges-in-2025"
)
PSN = "https://tech.yahoo.com/gaming/breaking-news/article/playstation-network-down-for-thousands-as-gta-6-launches-204149781.html"
PRICE = "https://www.techradar.com/gaming/we-finally-know-the-official-gta-6-price-its-expensive-but-not-too-bad"
ALINEA = "https://basic-tutorials.com/news/gta-6-sales-figures-3-79-billion-on-launch-day/"

FACTS: dict[str, Fact] = {
    f.key: f
    for f in [
        # --- Company (A) ---
        Fact(
            "day1_retail",
            3790,
            "$m",
            "Day-one retail sales worldwide (company estimate to end of 19 Nov 2026)",
            "Take-Two / Rockstar press release, Form 8-K exhibit 99.1",
            SEC_PR,
            "2026-11-20",
            "A",
        ),
        Fact(
            "prerelease_units",
            32.5,
            "m units",
            "Units sold before release",
            "Take-Two / Rockstar press release, Form 8-K exhibit 99.1",
            SEC_PR,
            "2026-11-20",
            "A",
        ),
        Fact(
            "metacritic",
            99,
            "score",
            "Metacritic score at launch",
            "Take-Two / Rockstar press release",
            SEC_PR,
            "2026-11-20",
            "A",
        ),
        Fact(
            "q3_guide_low",
            3350,
            "$m",
            "Net Bookings outlook, quarter to 31 Dec 2026 (low)",
            "Take-Two Q2 FY27 results, Form 8-K",
            SEC_Q2,
            "2026-11-09",
            "A",
        ),
        Fact(
            "q3_guide_high",
            3500,
            "$m",
            "Net Bookings outlook, quarter to 31 Dec 2026 (high)",
            "Take-Two Q2 FY27 results, Form 8-K",
            SEC_Q2,
            "2026-11-09",
            "A",
        ),
        Fact(
            "fy27_guide_low",
            8000,
            "$m",
            "Net Bookings outlook, year to 31 Mar 2027 (low)",
            "Take-Two Q2 FY27 results, Form 8-K",
            SEC_Q2,
            "2026-11-09",
            "A",
        ),
        Fact(
            "fy27_guide_high",
            8200,
            "$m",
            "Net Bookings outlook, year to 31 Mar 2027 (high)",
            "Take-Two Q2 FY27 results, Form 8-K",
            SEC_Q2,
            "2026-11-09",
            "A",
        ),
        Fact(
            "q2_fy27_bookings",
            1600,
            "$m",
            "Net Bookings, quarter to 30 Sep 2026 (down 18% year on year)",
            "Take-Two Q2 FY27 results, Form 8-K",
            SEC_Q2,
            "2026-11-09",
            "A",
        ),
        Fact(
            "q2_fy26_bookings",
            1960,
            "$m",
            "Net Bookings, quarter to 30 Sep 2025",
            "Take-Two Q2 FY27 results, Form 8-K",
            SEC_Q2,
            "2026-11-09",
            "A",
        ),
        Fact(
            "q3_fy26_bookings",
            1760,
            "$m",
            "Net Bookings, quarter to 31 Dec 2025 (no GTA VI)",
            "Take-Two Q3 FY26 results, Form 8-K",
            SEC_Q3_LY,
            "2026-02",
            "A",
        ),
        Fact(
            "price_standard",
            79.99,
            "$",
            "Standard Edition price (US)",
            "Rockstar announcement via TechRadar",
            PRICE,
            "2026-06",
            "A",
        ),
        Fact(
            "price_ultimate",
            99.99,
            "$",
            "Ultimate Edition price (US)",
            "Rockstar announcement via TechRadar",
            PRICE,
            "2026-06",
            "A",
        ),
        # --- Streaming (B) ---
        Fact(
            "hours_week1",
            420,
            "m hours",
            "Hours watched in launch week, Twitch + YouTube + Kick",
            "Streams Charts via Dexerto and IBTimes UK",
            DEXERTO,
            "2026-11-26",
            "B",
        ),
        Fact(
            "peak_viewers",
            7.91,
            "m",
            "Peak concurrent viewers across platforms",
            "Streams Charts via Dexerto",
            DEXERTO,
            "2026-11-26",
            "B",
        ),
        Fact(
            "previous_record_ratio",
            3,
            "x",
            "Launch-week hours vs previous record (Valorant beta, 2020): nearly 3x",
            "Streams Charts via Dexerto",
            DEXERTO,
            "2026-11-26",
            "B",
        ),
        Fact(
            "top_streamer_hours",
            11.43,
            "m hours",
            "TheBurntPeanut, most-watched GTA VI streamer in launch week",
            "Streams Charts via Dexerto",
            DEXERTO,
            "2026-11-26",
            "B",
        ),
        Fact(
            "speed_day1_hours",
            4.47,
            "m hours",
            "IShowSpeed, most-watched streamer in the first 24 hours",
            "Streams Charts day-one recap",
            SC_DAY1,
            "2026-11-20",
            "B",
        ),
        Fact(
            "channels_record",
            1056,
            "channels",
            "Channels that set an all-time peak-viewer record on GTA VI",
            "Streams Charts via Dexerto",
            DEXERTO,
            "2026-11-26",
            "B",
        ),
        Fact(
            "channels_10x",
            193,
            "channels",
            "Channels that reached at least 10x their previous record audience",
            "Streams Charts via Dexerto",
            DEXERTO,
            "2026-11-26",
            "B",
        ),
        Fact(
            "prelaunch_twitch_share",
            0.48,
            "share",
            "Twitch share of GTA VI hours watched, 1 Jul-16 Nov 2026",
            "Streams Charts via Net Influencer",
            SC_PRE,
            "2026-11-18",
            "B",
        ),
        Fact(
            "prelaunch_kick_share",
            0.26,
            "share",
            "Kick share of GTA VI hours watched, 1 Jul-16 Nov 2026",
            "Streams Charts via Net Influencer",
            SC_PRE,
            "2026-11-18",
            "B",
        ),
        Fact(
            "prelaunch_youtube_share",
            0.26,
            "share",
            "YouTube share of GTA VI hours watched, 1 Jul-16 Nov 2026",
            "Streams Charts via Net Influencer",
            SC_PRE,
            "2026-11-18",
            "B",
        ),
        # --- Internet infrastructure (B) ---
        Fact(
            "decix_global_tbps",
            33.01,
            "Tbit/s",
            "DE-CIX global peak during GTA VI pre-downloads (record)",
            "DE-CIX via IT Brief UK",
            DECIX,
            "2026-11",
            "B",
        ),
        Fact(
            "decix_fra_tbps",
            22.30,
            "Tbit/s",
            "DE-CIX Frankfurt peak (record)",
            "DE-CIX via IT Brief UK",
            DECIX,
            "2026-11",
            "B",
        ),
        Fact(
            "decix_fra_uplift",
            0.1906,
            "share",
            "Frankfurt peak above its previous record (January 2026)",
            "DE-CIX via IT Brief UK",
            DECIX,
            "2026-11",
            "B",
        ),
        Fact(
            "decix_2025_eb",
            79,
            "EB",
            "Data exchanged at all DE-CIX exchanges in the whole of 2025",
            "DE-CIX press release",
            DECIX_YEAR,
            "2026-01-20",
            "A",
        ),
        Fact(
            "game_size_gb",
            210,
            "GB",
            "Approximate download size used by DE-CIX in its calculation",
            "DE-CIX via IT Brief UK",
            DECIX,
            "2026-11",
            "B",
        ),
        Fact(
            "psn_reports",
            9000,
            "reports",
            "Downdetector reports of PlayStation Network problems at midnight launch",
            "Yahoo Tech",
            PSN,
            "2026-11-19",
            "C",
        ),
        # --- Unconfirmed third-party estimate (C) ---
        Fact(
            "alinea_week1_units",
            53,
            "m units",
            "Estimated PS5 + Xbox copies after one week (not confirmed)",
            "Alinea Analytics estimate via Basic Tutorials",
            ALINEA,
            "2026-11-27",
            "C",
        ),
    ]
}


def v(key: str) -> float:
    """The value of a fact."""
    return FACTS[key].value
