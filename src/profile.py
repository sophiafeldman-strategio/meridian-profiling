"""Profile nulls, types, ranges, allowed values, and duplicates."""

import pandas as pd
from pandas import DataFrame

from models import BlankCount, ClientSchema, ColumnScope, Dimension, Finding, ProfileResult, ValueRange

PRODUCTS = {
    "Equities", "Fixed Income", "ETFs", "Options", "FX",
    "Mutual Funds", "Structured Products", "Cash Management",
}
CHANNELS = {"Email", "Phone", "Relationship Manager", "Mobile App", "Web Portal"}
INTEGER_COLUMNS = [
    "digital.logins_last_90d",
    "trading.trades_last_12m",
    "service.support_tickets_12m",
    "service.complaints_12m",
]
DECIMAL_COLUMNS = ["portfolio_value_usd", "trading.avg_trade_value_usd"]
DATE_COLUMNS = [
    "date_of_birth", "registration_date", "kyc_review_date",
    "snapshot_date", "digital.last_login_date",
]
ACTIVITY_COLUMNS = [
    "snapshot_date",
    "digital.digital_banking_enrolled",
    "digital.last_login_date",
    "digital.logins_last_90d",
    "trading.trades_last_12m",
    "trading.avg_trade_value_usd",
    "service.support_tickets_12m",
    "service.complaints_12m",
    "service.preferred_channel",
    "products_held",
]


def _cell_is_missing(value: object) -> bool:
    """True when one cell is None, NA, NaN, or only spaces. A list counts as filled."""
    if isinstance(value, list):
        return False
    if value is None or value is pd.NA:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        return False
    return str(value).strip() == ""


def is_blank_cell(series: pd.Series) -> pd.Series:
    """Mark the empty cells in one column.

    Args:
        series (pd.Series): One column.
    Returns:
        pd.Series: True for each empty cell.
    """
    return series.map(_cell_is_missing)


def missing_as_false(mask: pd.Series) -> pd.Series:
    """Turn a row mask into True or False.

    Args:
        mask (pd.Series): True, False, or empty for each row.
    Returns:
        pd.Series: The same mask, with empty cells set to False.
    """
    return mask.fillna(False).astype(bool)


def _cell_to_text(value: object) -> str:
    """Text for one example cell: "blank" when the cell is empty, otherwise the cell value."""
    return "blank" if _cell_is_missing(value) else str(value)


def _describe_first_match(df: DataFrame, matches: pd.Series, column: str) -> str:
    """One example for a finding: the client id and the bad value from the first matching row."""
    first_row = df.loc[matches].iloc[0]
    bad_value_text = _cell_to_text(first_row[column])
    if column == "client_id":
        return f"client_id={bad_value_text}"
    return f"client_id={_cell_to_text(first_row['client_id'])}, {column}={bad_value_text}"


def add_finding_if_any_rows(
    findings: list[Finding],
    dimension: Dimension,
    title: str,
    matches: pd.Series,
    df: DataFrame,
    column: str,
    impact: str,
) -> None:
    """Record one data-quality problem when any row has it.

    Args:
        findings (list[Finding]): The list being built. It is changed in place.
        dimension (Dimension): completeness, consistency, accuracy, timeliness, or validity.
        title (str): Heading for the finding in the report.
        matches (pd.Series): True for each row that has the problem.
        df (pd.DataFrame): The frame the matches belong to.
        column (str): The column whose value is shown in the example.
        impact (str): Why the problem matters to Meridian.
    Returns:
        None
    """
    matches = missing_as_false(matches)
    match_count = int(matches.sum())
    if match_count == 0:
        return
    findings.append(Finding(
        dimension=dimension,
        title=title,
        count=match_count,
        example=_describe_first_match(df, matches, column),
        impact=impact,
    ))


def _is_expected_blank(
    df: DataFrame, column: str, is_client_row: pd.Series, is_activity_row: pd.Series,
) -> pd.Series:
    """Mark the blanks in one column that the Data Description (Section 7) calls normal."""
    blank = is_blank_cell(df[column])
    if column == "phone":
        return blank & is_client_row
    if column == "relationship_manager_id":
        return blank & is_client_row
    if column == "date_of_birth":
        return blank & is_client_row & df["client_type"].fillna("").ne("Individual")
    if column == "kyc_review_date":
        return blank & is_client_row & df["kyc_status"].fillna("").eq("Pending")
    if column == "digital.last_login_date":
        return blank & is_activity_row
    if column == "trading.avg_trade_value_usd":
        trade_count = pd.to_numeric(df["trading.trades_last_12m"], errors="coerce").fillna(0)
        return blank & is_activity_row & trade_count.eq(0)
    return pd.Series(False, index=df.index)


def _rows_for(scopes: list[ColumnScope], column: str) -> pd.Series | None:
    """The rows one column is checked against, or None when the column is not checked."""
    found: pd.Series | None = None
    for scope in scopes:
        if scope.column == column:
            found = scope.rows
    return found


def _count_expected_and_unexpected_blanks(
    merged: DataFrame,
    scopes: list[ColumnScope],
    is_client_row: pd.Series,
    is_activity_row: pd.Series,
) -> tuple[list[BlankCount], list[Finding]]:
    """Count expected and unexpected blanks per column, then one finding per column with an unexpected blank."""
    blank_counts_per_column: list[BlankCount] = []
    unexpected_blank_findings: list[Finding] = []
    for scope in scopes:
        expected_blank = _is_expected_blank(merged, scope.column, is_client_row, is_activity_row)
        unexpected_blank = is_blank_cell(merged[scope.column]) & scope.rows & ~expected_blank
        blank_counts_per_column.append(BlankCount(
            column=scope.column,
            expected=int(expected_blank.sum()),
            unexpected=int(unexpected_blank.sum()),
        ))
        add_finding_if_any_rows(
            unexpected_blank_findings, "completeness", f"Unexpected blank {scope.column}", unexpected_blank, merged, scope.column,
            f"A blank {scope.column} is not an expected blank, so the row is incomplete for Meridian.",
        )
    return blank_counts_per_column, unexpected_blank_findings


def _find_unmatched_client_ids(merged: DataFrame) -> list[Finding]:
    """Find client rows with no activity, and activity rows with no client."""
    findings: list[Finding] = []
    add_finding_if_any_rows(
        findings, "completeness", "Client rows with no activity record",
        merged["_merge"].eq("left_only"), merged, "client_id",
        "The client has no engagement snapshot, so login and trade figures are missing.",
    )
    add_finding_if_any_rows(
        findings, "completeness", "Activity rows with no client record",
        merged["_merge"].eq("right_only"), merged, "client_id",
        "The activity cannot be tied to an account, a region, or a portfolio.",
    )
    return findings


def _find_badly_formatted_dates(merged: DataFrame, scopes: list[ColumnScope]) -> list[Finding]:
    """Find filled dates that are not YYYY-MM-DD."""
    findings: list[Finding] = []
    for column in DATE_COLUMNS:
        rows_to_check = _rows_for(scopes, column)
        if rows_to_check is None:
            continue
        as_date = pd.to_datetime(merged[column], format="%Y-%m-%d", errors="coerce")
        bad_format = rows_to_check & ~is_blank_cell(merged[column]) & as_date.isna()
        add_finding_if_any_rows(
            findings, "validity", f"{column} is not YYYY-MM-DD", bad_format, merged, column,
            "The date cannot be placed on the snapshot timeline.",
        )
    return findings


def _find_bad_numbers_and_ranges(
    merged: DataFrame, scopes: list[ColumnScope],
) -> tuple[list[ValueRange], list[Finding]]:
    """Each numeric column's range, then findings for values that do not convert, are not whole counts, or are negative."""
    range_table: list[ValueRange] = []
    findings: list[Finding] = []
    for column in INTEGER_COLUMNS + DECIMAL_COLUMNS:
        rows_to_check = _rows_for(scopes, column)
        if rows_to_check is None:
            continue
        as_number = pd.to_numeric(merged[column], errors="coerce")
        is_filled = rows_to_check & ~is_blank_cell(merged[column])
        add_finding_if_any_rows(
            findings, "validity", f"{column} is not a number",
            is_filled & as_number.isna(), merged, column,
            "The field cannot be summed or compared.",
        )
        if column in INTEGER_COLUMNS:
            add_finding_if_any_rows(
                findings, "validity", f"{column} is not a whole number",
                is_filled & as_number.notna() & as_number.mod(1).ne(0), merged, column,
                "A count with a fraction is not a usable activity total.",
            )
        add_finding_if_any_rows(
            findings, "accuracy", f"{column} is negative",
            is_filled & as_number.lt(0), merged, column,
            "A negative amount is not a balance or a count Meridian can report.",
        )
        converted_numbers = as_number.where(is_filled & as_number.notna())
        if converted_numbers.notna().any():
            range_table.append(ValueRange(
                column=column,
                minimum=float(converted_numbers.min()),
                maximum=float(converted_numbers.max()),
            ))
    return range_table, findings


def _find_values_outside_allowed_lists(
    merged: DataFrame,
    schema: ClientSchema,
    is_client_row: pd.Series,
    is_activity_row: pd.Series,
) -> list[Finding]:
    """Find filled values outside an allowed list."""
    findings: list[Finding] = []

    column = "digital.digital_banking_enrolled"
    if column in merged.columns:
        not_true_or_false = (
            is_activity_row
            & ~is_blank_cell(merged[column])
            & ~merged[column].astype(str).isin(["True", "False", "true", "false"])
        )
        add_finding_if_any_rows(
            findings, "validity", f"{column} is not true or false", not_true_or_false, merged, column,
            "Enrollment has to be yes or no before the digital channel can be counted.",
        )

    for field in schema.fields:
        allowed_values = field.allowed_values
        column = field.name
        if not allowed_values or column not in merged.columns:
            continue
        outside_allowed = is_client_row & ~is_blank_cell(merged[column]) & ~merged[column].isin(allowed_values)
        add_finding_if_any_rows(
            findings, "validity", f"{column} is outside the allowed list", outside_allowed, merged, column,
            "The value is not one Meridian's schema allows, so grouped counts will be wrong.",
        )

    column = "service.preferred_channel"
    if column in merged.columns:
        unknown_channel = is_activity_row & ~is_blank_cell(merged[column]) & ~merged[column].isin(CHANNELS)
        add_finding_if_any_rows(
            findings, "validity", f"{column} is outside the allowed list", unknown_channel, merged, column,
            "The contact channel is not one the service team can route.",
        )

    if "products_held" in merged.columns:
        def has_unknown_product(value: object) -> bool:
            """True when a products_held list names a product outside PRODUCTS."""
            return isinstance(value, list) and any(product not in PRODUCTS for product in value)

        unknown_product = is_activity_row & merged["products_held"].map(has_unknown_product)
        add_finding_if_any_rows(
            findings, "validity", "products_held includes a product outside the allowed list",
            unknown_product, merged, "products_held",
            "A product name outside the list cannot be counted in the product book.",
        )

    return findings


def _mark_exact_and_conflicting_duplicates(df: DataFrame, columns: list[str]) -> tuple[pd.Series, pd.Series]:
    """Mark rows whose client id repeats: exact copies, then rows that share an id and differ."""
    def cell_to_key_text(value: object) -> str:
        """Text for one cell, so whole rows can be compared."""
        return "" if value is None else str(value)

    row_as_text = df[columns].map(cell_to_key_text).apply(" | ".join, axis=1)
    client_id = df["client_id"].astype("string").fillna("").str.strip()
    id_repeats = client_id.duplicated(keep=False)
    rows_differ = row_as_text.groupby(client_id).transform("nunique").gt(1)
    return id_repeats & ~rows_differ, id_repeats & rows_differ


def _find_duplicate_client_ids(
    clients: DataFrame, activity: DataFrame, client_schema_columns: list[str],
) -> list[Finding]:
    """Find exact and conflicting duplicate client ids, for clients and for activity."""
    findings: list[Finding] = []
    exact_client_copies, conflicting_client_rows = _mark_exact_and_conflicting_duplicates(
        clients, client_schema_columns,
    )
    add_finding_if_any_rows(
        findings, "consistency", "BR-06 exact duplicate client rows",
        exact_client_copies, clients, "client_id",
        "The same client is stored twice, so the client count is inflated.",
    )
    add_finding_if_any_rows(
        findings, "consistency", "BR-06 same client id on different client rows",
        conflicting_client_rows, clients, "client_id",
        "One id points at two different clients, so the id cannot be trusted.",
    )
    exact_activity_copies, conflicting_activity_rows = _mark_exact_and_conflicting_duplicates(
        activity, list(activity.columns),
    )
    add_finding_if_any_rows(
        findings, "consistency", "Exact duplicate activity rows",
        exact_activity_copies, activity, "client_id",
        "The same engagement snapshot is stored twice.",
    )
    add_finding_if_any_rows(
        findings, "consistency", "Same client id on different activity rows",
        conflicting_activity_rows, activity, "client_id",
        "One client id has two different engagement snapshots.",
    )
    return findings


def profile(clients: DataFrame, activity: DataFrame, merged: DataFrame, schema: ClientSchema) -> ProfileResult:
    """Measure the merged client and activity data.

    Args:
        clients (pd.DataFrame): Client records, read as text.
        activity (pd.DataFrame): Flattened account activity.
        merged (pd.DataFrame): Outer merge of clients and activity on client_id.
        schema (ClientSchema): The client-records schema.
    Returns:
        ProfileResult: Blank counts, numeric ranges, match counts, and findings.
    """
    is_client_row = merged["_merge"].ne("right_only")
    is_activity_row = merged["_merge"].ne("left_only")
    client_schema_columns = [field.name for field in schema.fields if field.name in merged.columns]
    activity_columns = [column for column in ACTIVITY_COLUMNS if column in merged.columns]
    scopes = [
        ColumnScope(column=column, rows=is_client_row)
        for column in client_schema_columns
        if column not in activity_columns
    ]
    scopes.extend(ColumnScope(column=column, rows=is_activity_row) for column in activity_columns)

    blank_counts_per_column, unexpected_blank_findings = _count_expected_and_unexpected_blanks(
        merged, scopes, is_client_row, is_activity_row,
    )
    range_table, number_findings = _find_bad_numbers_and_ranges(merged, scopes)
    findings = (
        unexpected_blank_findings
        + _find_unmatched_client_ids(merged)
        + _find_badly_formatted_dates(merged, scopes)
        + number_findings
        + _find_values_outside_allowed_lists(merged, schema, is_client_row, is_activity_row)
        + _find_duplicate_client_ids(clients, activity, client_schema_columns)
    )

    matched_count = int(merged["_merge"].eq("both").sum())
    client_count = int(is_client_row.sum())
    return ProfileResult(
        findings=findings,
        blanks=blank_counts_per_column,
        ranges=range_table,
        client_rows=len(clients),
        activity_rows=len(activity),
        clients_without_activity=int(merged["_merge"].eq("left_only").sum()),
        activity_without_client=int(merged["_merge"].eq("right_only").sum()),
        match_rate=matched_count / client_count if client_count else 0.0,
    )
