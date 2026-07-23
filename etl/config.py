"""Shared constants for the ETL.

Everything that depends on the extract's date boundaries or on a judgement call
lives here, so a data refresh or a threshold change is a one-line edit rather
than a hunt through query code.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

# --- Extract boundaries -------------------------------------------------
# The brief states all three datasets cover 1 Jan 2022 - 1 Jul 2026, and the
# data agrees: the earliest placement starts 2022-01-01, the latest ends
# 2026-07-01, and every child still in care has a placement ending exactly
# 2026-07-01 (right-censored, not discharged).
WINDOW_START = date(2022, 1, 1)
AS_OF = date(2026, 7, 1)

# --- Engagement measurement ---------------------------------------------
# Six months is long enough to smooth over the gap between two placements but
# short enough to reflect a home's current posture. The comparison period is
# the six months before that, giving a like-for-like trend.
ENGAGEMENT_WINDOW_DAYS = 180

# A home occupied under a quarter of the recent window is materially
# disengaged. Sits well below the median open home, which is occupied 100% of
# the last six months.
DISENGAGED_THRESHOLD = 0.25

# A twenty-point drop in occupancy against the home's own previous six months.
# Homes that went on to close lost 24.4 points on average over their final six
# months, so this threshold sits just inside the observed exit pattern.
DECLINE_THRESHOLD = -0.20

# Renewal work that lands inside one quarter is "imminent" for a licensing
# worker planning their caseload.
IMMINENT_EXPIRY_DAYS = 90

# A home that accepts a span of four years or fewer is narrow enough that it
# constrains matching, and worth flagging when capacity is scarce.
NARROW_AGE_BAND_YEARS = 4

# --- Triage tiers -------------------------------------------------------
# Rule-based and deliberately legible: a licensing worker should be able to
# read the tier off the two facts shown next to it.
TIER_ACT_NOW = "Act now"
TIER_REACH_OUT = "Reach out"
TIER_CONFIRM = "Confirm renewal"
TIER_ROUTINE = "Routine"

TIER_ORDER = (TIER_ACT_NOW, TIER_REACH_OUT, TIER_CONFIRM, TIER_ROUTINE)

# --- Trend reporting ----------------------------------------------------
TRAILING_MONTHS = 12

# --- Paths --------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
DEFAULT_DB_PATH = REPO_ROOT / "backend" / "capacity.db"

PROVIDER_CSV = DATA_DIR / "provider_level.csv"
CHILD_CSV = DATA_DIR / "child_level.csv"
PLACEMENT_CSV = DATA_DIR / "placement_level.csv"

# Only these placements sit in a licensed foster home.
FOSTER_HOME = "foster_home"

# Ages the system plans around. `most_recent_age` reaches 18, but no child is
# recorded in care at 18, so the planning grid runs 0-17.
MIN_PLANNING_AGE = 0
MAX_PLANNING_AGE = 17
