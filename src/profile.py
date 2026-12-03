"""Profile nulls, types, ranges, allowed values, and duplicates."""

import pandas as pd
from pandas import DataFrame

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


def _cell_is_missing(value) -> bool:
    """True if one cell is empty: None, NA, NaN, or only spaces. A list counts as filled."""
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
    """True where a cell is empty. Creates a new series with True for each missing cell.

    Args:
        series: One column.
    Returns:
        A new series with True for each missing cell.
    """
    return series.map(_cell_is_missing)


def _missing_as_false(mask: pd.Series) -> pd.Series:
    """Turn a mask into True or False, with empty cells as False."""
    return mask.fillna(False).astype(bool)


def _cell_to_text(value) -> str:
    """Text for one example cell: "blank" for an empty cell, otherwise the value."""
    return "blank" if _cell_is_missing(value) else str(value)


def _describe_first_match(df: DataFrame, matches: pd.Series, column: str) -> str:
    """One example: the client id and the bad value."""
    first_row = df.loc[matches].iloc[0]
    bad_value_text = _cell_to_text(first_row[column])
    if column == "client_id":
        return f"client_id={bad_value_text}"
    return f"client_id={_cell_to_text(first_row['client_id'])}, {column}={bad_value_text}"


def _add_finding_if_any_rows(
    findings: list, dimension: str, title: str, matches: pd.Series, df: DataFrame, column: str, impact: str,
) -> None:
    """Record one data quality problem, if any row has it.

    Counts the True rows in matches. If there are none, nothing is added.
    Otherwise one dictionary is appended to findings, with the first matching
    row as the example. The report prints each dictionary as one finding.

    Args:
        findings: The list being built. It is changed in place.
        dimension: completeness, consistency, accuracy, timeliness, or validity.
        title: Heading for the finding in the report.
        matches: True for each row that has the problem.
        df: The frame the matches belong to.
        column: The column whose value is shown in the example.
        impact: Why the problem matters to Meridian.
    """
    matches = _missing_as_false(matches)
    match_count = int(matches.sum())
    if match_count == 0:
        return
    findings.append({
        "dimension": dimension,
        "title": title,
        "count": match_count,
        "example": _describe_first_match(df, matches, column),
        "impact": impact,
    })


def _is_expected_blank(df: DataFrame, column: str, is_client_row: pd.Series, is_activity_row: pd.Series) -> pd.Series:
    """Blanks the Data Description (section 7) says are normal for this column.
    date_of_birth is empty for non-Individual clients.
    relationship_manager_id is empty for clients without a dedicated RM.
    kyc_review_date is empty when kyc_status is Pending.
    phone is optional.
    portfolio_value_usd is 0.00 for Pending accounts.
    last_login_date is null when a client has never logged in.
    avg_trade_value_usd is null when trades_last_12m is 0."""
    blank = is_blank_cell(df[column])
    # Phone is optional.
    if column == "phone":
        return blank & is_client_row
    # Not every client has a dedicated relationship manager.
    if column == "relationship_manager_id":
        return blank & is_client_row
    # Only Individual clients have a date of birth.
    if column == "date_of_birth":
        return blank & is_client_row & df["client_type"].fillna("").ne("Individual")
    # A Pending KYC has not been reviewed yet.
    if column == "kyc_review_date":
        return blank & is_client_row & df["kyc_status"].fillna("").eq("Pending")
    # The client has never logged in.
    if column == "digital.last_login_date":
        return blank & is_activity_row
    # No trades means no average trade value.
    if column == "trading.avg_trade_value_usd":
        trade_count = pd.to_numeric(df["trading.trades_last_12m"], errors="coerce").fillna(0)
        return blank & is_activity_row & trade_count.eq(0)
    return pd.Series(False, index=df.index)


def _count_expected_and_unexpected_blanks(
    merged: DataFrame, rows_to_check_by_column: dict, is_client_row: pd.Series, is_activity_row: pd.Series,
) -> tuple[list, list]:
    """Count expected and unexpected blanks in every checked column.

    Returns:
        blank_counts_per_column: one dictionary per column with its expected and
            unexpected blank counts. The report prints it as the Blanks table.
        unexpected_blank_findings: one finding per column that has unexpected blanks.
    """
    blank_counts_per_column = []
    unexpected_blank_findings = []
    for column, rows_to_check in rows_to_check_by_column.items():
        expected_blank = _is_expected_blank(merged, column, is_client_row, is_activity_row)
        unexpected_blank = is_blank_cell(merged[column]) & rows_to_check & ~expected_blank
        blank_counts_per_column.append({
            "column": column,
            "expected": int(expected_blank.sum()),
            "unexpected": int(unexpected_blank.sum()),
        })
        _add_finding_if_any_rows(
            unexpected_blank_findings, "completeness", f"Unexpected blank {column}", unexpected_blank, merged, column,
            f"A blank {column} is not an expected blank, so the row is incomplete for Meridian.",
        )
    return blank_counts_per_column, unexpected_blank_findings


def _find_unmatched_client_ids(merged: DataFrame) -> list:
    """Find client rows with no activity, and activity rows with no client."""
    findings = []
    _add_finding_if_any_rows(
        findings, "completeness", "Client rows with no activity record",
        merged["_merge"].eq("left_only"), merged, "client_id",
        "The client has no engagement snapshot, so login and trade figures are missing.",
    )
    _add_finding_if_any_rows(
        findings, "completeness", "Activity rows with no client record",
        merged["_merge"].eq("right_only"), merged, "client_id",
        "The activity cannot be tied to an account, a region, or a portfolio.",
    )
    return findings


def _find_badly_formatted_dates(merged: DataFrame, rows_to_check_by_column: dict) -> list:
    """Find filled dates that are not YYYY-MM-DD."""
    findings = []
    for column in DATE_COLUMNS:
        if column not in rows_to_check_by_column:
            continue
        as_date = pd.to_datetime(merged[column], format="%Y-%m-%d", errors="coerce")
        bad_format = rows_to_check_by_column[column] & ~is_blank_cell(merged[column]) & as_date.isna()
        _add_finding_if_any_rows(
            findings, "validity", f"{column} is not YYYY-MM-DD", bad_format, merged, column,
            "The date cannot be placed on the snapshot timeline.",
        )
    return findings


def _find_bad_numbers_and_ranges(merged: DataFrame, rows_to_check_by_column: dict) -> tuple[list, list]:
    """Find filled numbers that do not convert, are not whole counts, or are negative.

    Returns:
        The range table (minimum and maximum of the values that convert) and the findings.
    """
    range_table = []
    findings = []
    for column in INTEGER_COLUMNS + DECIMAL_COLUMNS:
        if column not in rows_to_check_by_column:
            continue
        as_number = pd.to_numeric(merged[column], errors="coerce")
        is_filled = rows_to_check_by_column[column] & ~is_blank_cell(merged[column])
        _add_finding_if_any_rows(
            findings, "validity", f"{column} is not a number",
            is_filled & as_number.isna(), merged, column,
            "The field cannot be summed or compared.",
        )
        if column in INTEGER_COLUMNS:
            _add_finding_if_any_rows(
                findings, "validity", f"{column} is not a whole number",
                is_filled & as_number.notna() & as_number.mod(1).ne(0), merged, column,
                "A count with a fraction is not a usable activity total.",
            )
        _add_finding_if_any_rows(
            findings, "accuracy", f"{column} is negative",
            is_filled & as_number.lt(0), merged, column,
            "A negative amount is not a balance or a count Meridian can report.",
        )
        converted_numbers = as_number.where(is_filled & as_number.notna())
        if converted_numbers.notna().any():
            range_table.append({
                "column": column,
                "minimum": converted_numbers.min(),
                "maximum": converted_numbers.max(),
            })
    return range_table, findings


def _find_values_outside_allowed_lists(
    merged: DataFrame, schema: dict, is_client_row: pd.Series, is_activity_row: pd.Series,
) -> list:
    """Find filled values outside an allowed list: enrollment, schema enums, channel, products."""
    findings = []

    column = "digital.digital_banking_enrolled"
    if column in merged.columns:
        not_true_or_false = (
            is_activity_row
            & ~is_blank_cell(merged[column])
            & ~merged[column].astype(str).isin(["True", "False", "true", "false"])
        )
        _add_finding_if_any_rows(
            findings, "validity", f"{column} is not true or false", not_true_or_false, merged, column,
            "Enrollment has to be yes or no before the digital channel can be counted.",
        )

    for field in schema["fields"]:
        allowed_values = field.get("allowed_values")
        column = field["name"]
        if not allowed_values or column not in merged.columns:
            continue
        outside_allowed = is_client_row & ~is_blank_cell(merged[column]) & ~merged[column].isin(allowed_values)
        _add_finding_if_any_rows(
            findings, "validity", f"{column} is outside the allowed list", outside_allowed, merged, column,
            "The value is not one Meridian's schema allows, so grouped counts will be wrong.",
        )

    column = "service.preferred_channel"
    if column in merged.columns:
        unknown_channel = is_activity_row & ~is_blank_cell(merged[column]) & ~merged[column].isin(CHANNELS)
        _add_finding_if_any_rows(
            findings, "validity", f"{column} is outside the allowed list", unknown_channel, merged, column,
            "The contact channel is not one the service team can route.",
        )

    if "products_held" in merged.columns:
        def has_unknown_product(value):
            """True if a products_held list names a product outside PRODUCTS."""
            return isinstance(value, list) and any(product not in PRODUCTS for product in value)

        unknown_product = is_activity_row & merged["products_held"].map(has_unknown_product)
        _add_finding_if_any_rows(
            findings, "validity", "products_held includes a product outside the allowed list",
            unknown_product, merged, "products_held",
            "A product name outside the list cannot be counted in the product book.",
        )

    return findings


def _mark_exact_and_conflicting_duplicates(df: DataFrame, columns: list[str]) -> tuple[pd.Series, pd.Series]:
    """Rows whose client id repeats: exact copies, then conflicting rows."""
    def cell_to_key_text(value):
        """Text for one cell, so whole rows can be compared. None becomes an empty string."""
        return "" if value is None else str(value)

    row_as_text = df[columns].map(cell_to_key_text).apply(" | ".join, axis=1)
    client_id = df["client_id"].astype("string").fillna("").str.strip()
    id_repeats = client_id.duplicated(keep=False)
    rows_differ = row_as_text.groupby(client_id).transform("nunique").gt(1)
    return id_repeats & ~rows_differ, id_repeats & rows_differ


def _find_duplicate_client_ids(clients: DataFrame, activity: DataFrame, client_schema_columns: list[str]) -> list:
    """Find exact and conflicting duplicate client ids in each dataset."""
    findings = []
    exact_client_copies, conflicting_client_rows = _mark_exact_and_conflicting_duplicates(
        clients, client_schema_columns,
    )
    _add_finding_if_any_rows(
        findings, "consistency", "BR-06 exact duplicate client rows",
        exact_client_copies, clients, "client_id",
        "The same client is stored twice, so the client count is inflated.",
    )
    _add_finding_if_any_rows(
        findings, "consistency", "BR-06 same client id on different client rows",
        conflicting_client_rows, clients, "client_id",
        "One id points at two different clients, so the id cannot be trusted.",
    )
    exact_activity_copies, conflicting_activity_rows = _mark_exact_and_conflicting_duplicates(
        activity, list(activity.columns),
    )
    _add_finding_if_any_rows(
        findings, "consistency", "Exact duplicate activity rows",
        exact_activity_copies, activity, "client_id",
        "The same engagement snapshot is stored twice.",
    )
    _add_finding_if_any_rows(
        findings, "consistency", "Same client id on different activity rows",
        conflicting_activity_rows, activity, "client_id",
        "One client id has two different engagement snapshots.",
    )
    return findings


def profile(clients: DataFrame, activity: DataFrame, merged: DataFrame, schema: dict) -> dict:
    """Measure the merged client and activity data.

    Counts expected and unexpected blanks, values that will not convert,
    numeric ranges, values outside an allowed list, and duplicate client ids.

    Args:
        clients: Client records, read as text.
        activity: Flattened account activity.
        merged: Outer merge of clients and activity on client_id.
        schema: client_records_schema.json.
    Returns:
        Summary counts, null table, ranges, and findings.
    """
    is_client_row = merged["_merge"].ne("right_only")
    is_activity_row = merged["_merge"].ne("left_only")
    client_schema_columns = [field["name"] for field in schema["fields"] if field["name"] in merged.columns]
    activity_columns = [column for column in ACTIVITY_COLUMNS if column in merged.columns]
    rows_to_check_by_column = {column: is_client_row for column in client_schema_columns}
    rows_to_check_by_column.update({column: is_activity_row for column in activity_columns})

    blank_counts_per_column, unexpected_blank_findings = _count_expected_and_unexpected_blanks(
        merged, rows_to_check_by_column, is_client_row, is_activity_row,
    )
    range_table, number_findings = _find_bad_numbers_and_ranges(merged, rows_to_check_by_column)
    findings = (
        unexpected_blank_findings
        + _find_unmatched_client_ids(merged)
        + _find_badly_formatted_dates(merged, rows_to_check_by_column)
        + number_findings
        + _find_values_outside_allowed_lists(merged, schema, is_client_row, is_activity_row)
        + _find_duplicate_client_ids(clients, activity, client_schema_columns)
    )

    matched_count = int(merged["_merge"].eq("both").sum())
    client_count = int(is_client_row.sum())
    return {
        "findings": findings,
        "nulls": blank_counts_per_column,
        "ranges": range_table,
        "client_rows": len(clients),
        "activity_rows": len(activity),
        "clients_without_activity": int(merged["_merge"].eq("left_only").sum()),
        "activity_without_client": int(merged["_merge"].eq("right_only").sum()),
        "match_rate": matched_count / client_count if client_count else 0,
    }
