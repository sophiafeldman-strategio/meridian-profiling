"""Typed records shared by load, profile, validate, and report."""

from dataclasses import dataclass
from typing import Literal

import pandas as pd

Dimension = Literal["completeness", "consistency", "accuracy", "timeliness", "validity"]


@dataclass(frozen=True)
class Finding:
    """One data-quality problem, with a count and a single example."""

    dimension: Dimension
    title: str
    count: int
    example: str
    impact: str


@dataclass(frozen=True)
class BlankCount:
    """How many blanks in one column are expected, and how many are not."""

    column: str
    expected: int
    unexpected: int


@dataclass(frozen=True)
class ValueRange:
    """The smallest and largest number in one column."""

    column: str
    minimum: float
    maximum: float


@dataclass(frozen=True)
class ProfileResult:
    """Counts and findings from measuring the merged client and activity data."""

    findings: list[Finding]
    blanks: list[BlankCount]
    ranges: list[ValueRange]
    client_rows: int
    activity_rows: int
    clients_without_activity: int
    activity_without_client: int
    match_rate: float


@dataclass(frozen=True)
class RegionCountries:
    """One region and the countries that belong to it."""

    region: str
    countries: list[str]


@dataclass(frozen=True)
class SchemaField:
    """One column described by the client-records schema."""

    name: str
    pattern: str | None
    allowed_values: list[str]
    rules: list[str]


@dataclass(frozen=True)
class ClientSchema:
    """The parts of the client-records schema the pipeline uses."""

    as_of_date: str
    fields: list[SchemaField]
    region_countries: list[RegionCountries]


@dataclass(frozen=True)
class ColumnScope:
    """A column, and the rows that column is checked against."""

    column: str
    rows: pd.Series


@dataclass(frozen=True)
class LoadedTable:
    """One input table, plus any CSV rows Pandas could not parse."""

    frame: pd.DataFrame
    bad_rows: list[list[str]]
