"""Typed loading of the three source extracts.

The CSVs use ``M/D/YY`` dates and the literal string ``NA`` for missing values,
so both are handled explicitly rather than left to pandas' inference. Parsing is
strict: an unparseable date raises instead of silently becoming ``NaT``, because
a date that quietly disappears would understate capacity rather than fail loudly.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from .config import AS_OF, CHILD_CSV, FOSTER_HOME, PLACEMENT_CSV, PROVIDER_CSV, WINDOW_START

DATE_FORMAT = "%m/%d/%y"
NA_TOKENS = ["NA"]
RESOURCE_TYPES = frozenset({FOSTER_HOME, "kin", "nonfamily"})


def _read_csv(path: Path) -> pd.DataFrame:
    """Read source fields as text so validation sees the original spelling.

    Pandas' type inference accepts values such as ``1.0`` and ``1e3`` as
    identifiers and treats strings including ``N/A`` and ``null`` as missing
    by default. The extract contract uses only the literal ``NA`` sentinel, so
    we keep every other token intact and convert fields deliberately.
    """
    return pd.read_csv(
        path,
        dtype="string",
        na_values=NA_TOKENS,
        keep_default_na=False,
    )


def _parse_dates(frame: pd.DataFrame, columns: list[str], *, required: set[str]) -> None:
    """Parse ``columns`` in place, raising if a value present in the CSV is unparseable.

    ``required`` names the columns that may not be null *after* parsing.
    ``discharge_date`` is legitimately null (the child is still in care), so it
    is parsed but not required.
    """
    for column in columns:
        raw = frame[column]
        parsed = pd.to_datetime(raw, format=DATE_FORMAT, errors="coerce")

        # A value that was present but failed to parse is a real problem.
        corrupt = raw.notna() & parsed.isna()
        if corrupt.any():
            sample = raw[corrupt].head(5).tolist()
            raise ValueError(
                f"{column}: {int(corrupt.sum())} value(s) do not match {DATE_FORMAT!r}; "
                f"first offenders: {sample}"
            )
        if column in required and parsed.isna().any():
            raise ValueError(f"{column}: unexpected missing values in a required date column")

        frame[column] = parsed.dt.date


def _parse_integer(
    frame: pd.DataFrame,
    column: str,
    *,
    label: str,
    nullable: bool = False,
    minimum: int | None = None,
    maximum: int | None = None,
) -> None:
    """Parse a base-10 integer column without accepting float/scientific forms."""
    raw = frame[column]
    if not nullable and raw.isna().any():
        raise ValueError(f"{label}: {column} has unexpected missing values")

    malformed = raw.notna() & ~raw.str.fullmatch(r"\d+", na=False)
    if malformed.any():
        sample = raw[malformed].head(5).tolist()
        raise ValueError(
            f"{label}: {column} must contain base-10 integers; first offenders: {sample}"
        )

    parsed = pd.to_numeric(raw, errors="raise").astype("Int64")
    if minimum is not None:
        below = parsed.notna() & (parsed < minimum)
        if below.any():
            raise ValueError(f"{label}: {column} must be at least {minimum}")
    if maximum is not None:
        above = parsed.notna() & (parsed > maximum)
        if above.any():
            raise ValueError(f"{label}: {column} must be at most {maximum}")

    frame[column] = parsed if nullable else parsed.astype("int64")


def _strip_required_text(frame: pd.DataFrame, columns: tuple[str, ...], *, label: str) -> None:
    for column in columns:
        frame[column] = frame[column].str.strip()
        missing = frame[column].isna() | frame[column].eq("")
        if missing.any():
            raise ValueError(f"{label}: {column} has {int(missing.sum())} empty value(s)")


def load_providers(path: Path = PROVIDER_CSV) -> pd.DataFrame:
    """One row per licensed foster home."""
    frame = _read_csv(path)
    expected = {
        "id_provider", "license_start_date", "license_end_date", "county_provider",
        "n_days_licensed", "n_days_active", "min_age", "max_age",
    }
    _require_columns(frame, expected, "provider_level")
    _parse_dates(
        frame,
        ["license_start_date", "license_end_date"],
        required={"license_start_date", "license_end_date"},
    )

    _parse_integer(frame, "id_provider", label="provider_level", minimum=1)
    if frame["id_provider"].duplicated().any():
        raise ValueError("provider_level: id_provider is not unique")

    inverted = frame["license_end_date"] <= frame["license_start_date"]
    if inverted.any():
        raise ValueError(f"provider_level: {int(inverted.sum())} license(s) end on or before they start")

    _strip_required_text(frame, ("county_provider",), label="provider_level")
    _parse_integer(frame, "n_days_licensed", label="provider_level", minimum=1)
    _parse_integer(frame, "n_days_active", label="provider_level", minimum=0)
    _parse_integer(frame, "min_age", label="provider_level", minimum=0, maximum=18)
    _parse_integer(frame, "max_age", label="provider_level", minimum=0, maximum=18)

    stated_span = [
        (end - start).days
        for start, end in zip(
            frame["license_start_date"], frame["license_end_date"], strict=True
        )
    ]
    wrong_span = frame["n_days_licensed"] != stated_span
    if wrong_span.any():
        raise ValueError(
            f"provider_level: {int(wrong_span.sum())} n_days_licensed value(s) "
            "do not match the license date span"
        )

    inverted_age = frame["min_age"] > frame["max_age"]
    if inverted_age.any():
        raise ValueError(
            f"provider_level: {int(inverted_age.sum())} age range(s) have min_age above max_age"
        )
    return frame


def load_children(path: Path = CHILD_CSV) -> pd.DataFrame:
    """One row per child in care during the window.

    ``discharge_date`` is null for children still in care; ``age_at_removal`` and
    ``most_recent_age`` are null for six children and are kept as nullable
    integers so those rows survive rather than being coerced to a fake age.
    """
    frame = _read_csv(path)
    expected = {
        "id_child", "removal_date", "discharge_date",
        "age_at_removal", "most_recent_age", "removal_county",
    }
    _require_columns(frame, expected, "child_level")
    _parse_dates(frame, ["removal_date", "discharge_date"], required={"removal_date"})

    _parse_integer(frame, "id_child", label="child_level", minimum=1)
    if frame["id_child"].duplicated().any():
        raise ValueError("child_level: id_child is not unique")

    _strip_required_text(frame, ("removal_county",), label="child_level")
    for column in ("age_at_removal", "most_recent_age"):
        _parse_integer(
            frame,
            column,
            label="child_level",
            nullable=True,
            minimum=0,
            maximum=18,
        )

    before_removal = pd.Series(
        [
            pd.notna(discharge) and discharge <= removal
            for removal, discharge in zip(
                frame["removal_date"], frame["discharge_date"], strict=True
            )
        ],
        index=frame.index,
    )
    if before_removal.any():
        raise ValueError(
            f"child_level: {int(before_removal.sum())} discharge date(s) "
            "are on or before removal"
        )
    outside_window = pd.Series(
        [
            removal < WINDOW_START
            or (pd.notna(discharge) and discharge > AS_OF)
            for removal, discharge in zip(
                frame["removal_date"], frame["discharge_date"], strict=True
            )
        ],
        index=frame.index,
    )
    if outside_window.any():
        raise ValueError(
            f"child_level: {int(outside_window.sum())} row(s) fall outside "
            f"{WINDOW_START.isoformat()} through {AS_OF.isoformat()}"
        )
    frame["in_care"] = frame["discharge_date"].isna()
    return frame


def load_placements(path: Path = PLACEMENT_CSV) -> pd.DataFrame:
    """One row per placement episode, all resource types."""
    frame = _read_csv(path)
    expected = {
        "id_child", "placement_start_date", "placement_end_date",
        "resource_type_on_this_placement", "placement_index",
        "removal_county", "placement_county", "id_provider", "placement_length",
    }
    _require_columns(frame, expected, "placement_level")
    _parse_dates(
        frame,
        ["placement_start_date", "placement_end_date"],
        required={"placement_start_date", "placement_end_date"},
    )

    inverted = frame["placement_end_date"] <= frame["placement_start_date"]
    if inverted.any():
        raise ValueError(f"placement_level: {int(inverted.sum())} placement(s) end on or before they start")

    _parse_integer(frame, "id_child", label="placement_level", minimum=1)
    _parse_integer(frame, "placement_index", label="placement_level", minimum=1)
    _parse_integer(
        frame,
        "id_provider",
        label="placement_level",
        nullable=True,
        minimum=1,
    )
    _parse_integer(frame, "placement_length", label="placement_level", minimum=1)
    _strip_required_text(
        frame,
        ("resource_type_on_this_placement", "removal_county", "placement_county"),
        label="placement_level",
    )

    unknown_types = ~frame["resource_type_on_this_placement"].isin(RESOURCE_TYPES)
    if unknown_types.any():
        values = sorted(frame.loc[unknown_types, "resource_type_on_this_placement"].unique())
        raise ValueError(f"placement_level: unsupported resource type(s) {values}")

    foster_missing = (
        frame["resource_type_on_this_placement"].eq(FOSTER_HOME)
        & frame["id_provider"].isna()
    )
    if foster_missing.any():
        raise ValueError("placement_level: a foster_home placement is missing id_provider")
    kin_with_provider = (
        frame["resource_type_on_this_placement"].eq("kin")
        & frame["id_provider"].notna()
    )
    if kin_with_provider.any():
        raise ValueError("placement_level: a kin placement unexpectedly has id_provider")

    duplicate_episode = frame.duplicated(["id_child", "placement_index"])
    if duplicate_episode.any():
        raise ValueError(
            f"placement_level: {int(duplicate_episode.sum())} duplicate "
            "(id_child, placement_index) episode(s)"
        )

    wrong_length = frame["placement_length"] != [
        (end - start).days
        for start, end in zip(
            frame["placement_start_date"], frame["placement_end_date"], strict=True
        )
    ]
    if wrong_length.any():
        raise ValueError(
            f"placement_level: {int(wrong_length.sum())} placement_length value(s) "
            "do not match the placement date span"
        )

    outside_window = (frame["placement_start_date"] < WINDOW_START) | (
        frame["placement_end_date"] > AS_OF
    )
    if outside_window.any():
        raise ValueError(
            f"placement_level: {int(outside_window.sum())} row(s) fall outside "
            f"{WINDOW_START.isoformat()} through {AS_OF.isoformat()}"
        )
    return frame


def foster_home_placements(placements: pd.DataFrame) -> pd.DataFrame:
    """Placements that sit in a licensed foster home.

    Only these rows can be attributed to a provider in the licensed-home
    extract. ``kin`` rows carry no provider id, and ``nonfamily`` rows point at
    330 provider ids that do not appear in provider_level (congregate care).
    """
    subset = placements[placements["resource_type_on_this_placement"] == FOSTER_HOME]
    if subset["id_provider"].isna().any():
        raise ValueError("placement_level: a foster_home placement is missing id_provider")
    return subset.copy()


def _require_columns(frame: pd.DataFrame, expected: set[str], label: str) -> None:
    missing = expected - set(frame.columns)
    if missing:
        raise ValueError(f"{label}: missing expected column(s) {sorted(missing)}")


def date_bounds(frame: pd.DataFrame, columns: list[str]) -> tuple[date, date]:
    """Min and max across the given date columns, ignoring nulls."""
    stacked = pd.concat([frame[column] for column in columns]).dropna()
    return stacked.min(), stacked.max()
