"""Check client records against the schema and business rules BR-01 to BR-05.

BR-06 (client id unique) is reported by profile, as exact copies and conflicting rows.
"""

from pathlib import Path

import pandas as pd
from pandas import DataFrame

from models import ClientSchema, Finding
from profile import add_finding_if_any_rows, is_blank_cell, missing_as_false

REFERENCE_PATH = Path("data/meridian_relationship_managers.csv")
KYC_DAYS = 1095 # 1095 days is the maximum allowed time between a KYC review and the snapshot date as of BR-05


def validate(df: DataFrame, schema: ClientSchema, reference_path: Path = REFERENCE_PATH) -> list[Finding]:
    """Check the merged frame against the schema and business rules.

    Args:
        df (pd.DataFrame): Client records outer-merged with account activity.
        schema (ClientSchema): The client-records schema. Its as_of_date is the snapshot date.
        reference_path (Path): The relationship-manager CSV. A filled manager id is looked up there.
    Returns:
        list[Finding]: One finding per failed check. Each has a dimension, count, example, and impact.
    Raises:
        FileNotFoundError: The relationship-manager file is missing.
    """
    findings: list[Finding] = []
    if not reference_path.is_file():
        raise FileNotFoundError(f"Cannot read {reference_path}. The file is missing.")
    reference = pd.read_csv(reference_path, dtype="string")
    client_rows = missing_as_false(df["_merge"].ne("right_only")) if "_merge" in df.columns else pd.Series(True, index=df.index) # returns rows true: with client id, false: without client id
    as_of = pd.Timestamp(schema.as_of_date) # the snapshot date

    # BR-01 Schema columns missing from the client file add to findings in the validity dimension
    missing = [field.name for field in schema.fields if field.name not in df.columns]
    if missing:
        findings.append(Finding(
            dimension="validity",
            title="Schema columns missing from the client file",
            count=len(missing),
            example=missing[0],
            impact="A missing column cannot be validated, profiled, or passed to the risk model.",
        ))

    # check each field in the schema
    for field in schema.fields:
        column = field.name
        if column not in df.columns:
            continue
        filled = client_rows & ~is_blank_cell(df[column]) # uses the series of true rows from missing_as_false to identify rows with a value in the column
        if field.pattern:
            bad = filled & ~df[column].astype("string").str.match(field.pattern, na=False) # bad columns are rows with a value that does not match the pattern
            add_finding_if_any_rows(
                findings, "validity", f"{column} does not match the schema pattern",
                bad, df, column,
                "The value does not match the format Meridian's schema requires.",
            )
        if "no leading or trailing whitespace" in field.rules:
            text = df[column].astype("string")
            bad = filled & text.ne(text.str.strip()) 
            add_finding_if_any_rows(
                findings, "validity", f"{column} has leading or trailing spaces",
                bad, df, column,
                "The name will not match another system that stores it without the extra spaces.",
            )

    if "portfolio_value_usd" in df.columns:
        text = df["portfolio_value_usd"].astype("string").str.strip() # strip whitespace from the value
        number = pd.to_numeric(df["portfolio_value_usd"], errors="coerce") # convert the value to a number, coercing (forcing errors) to NaN
        filled = client_rows & ~is_blank_cell(df["portfolio_value_usd"]) & number.notna()
        add_finding_if_any_rows(
            findings, "validity", "portfolio_value_usd does not have 2 decimal places",
            filled & ~text.str.match(r"^-?\d+\.\d{2}$", na=False), df, "portfolio_value_usd",
            "The balance is not in the cents format the schema requires.",
        )

    if "relationship_manager_id" in df.columns:
        manager_id = df["relationship_manager_id"].astype("string").str.strip() # strip whitespace from the value
        known = set(reference["rm_id"].astype("string").str.strip()) # set of known manager ids
        filled = client_rows & ~is_blank_cell(df["relationship_manager_id"]) # client rows and is not blank relationship manager 
        add_finding_if_any_rows(
            findings, "validity", "relationship_manager_id is not on the manager list",
            filled & manager_id.str.match(r"^RM-\d{3}$", na=False) & ~manager_id.isin(known),
            df, "relationship_manager_id",
            "The client cannot be joined to a desk or a manager region.",
        )

    if {"client_type", "date_of_birth"} <= set(df.columns):
        filled_dob = client_rows & ~is_blank_cell(df["date_of_birth"])
        other_type = df["client_type"].isin(["Corporate", "Institutional", "Trust"]) # checks rule BR-02
        add_finding_if_any_rows(
            findings, "validity", "date_of_birth is filled for a non-Individual client",
            filled_dob & other_type, df, "date_of_birth",
            "Only an Individual client should have a date of birth.",
        )

    # check each region and country in the schema BR-01
    memberships = schema.region_countries
    region_names = [membership.region for membership in memberships]
    valid_pairs = {
        f"{membership.region}|{country}"
        for membership in memberships
        for country in membership.countries
    }
    pair = df["region"].fillna("") + "|" + df["country"].fillna("")
    add_finding_if_any_rows(
        findings, "consistency", "BR-01 country is not in the client's region",
        client_rows & df["region"].isin(region_names) & ~pair.isin(valid_pairs),
        df, "country",
        "The client would be counted in a region they are not in.",
    )

    # check each date of birth DOB for rule BR-02 (must be >18 yrs on registration date)
    dob = pd.to_datetime(df["date_of_birth"], format="%Y-%m-%d", errors="coerce")
    registered = pd.to_datetime(df["registration_date"], format="%Y-%m-%d", errors="coerce")
    birthday_not_yet = (registered.dt.month < dob.dt.month) | (
        (registered.dt.month == dob.dt.month) & (registered.dt.day < dob.dt.day)
    )
    age = registered.dt.year - dob.dt.year - birthday_not_yet.fillna(False).astype(int)
    individual = client_rows & df["client_type"].fillna("").eq("Individual")
    add_finding_if_any_rows(
        findings, "accuracy", "BR-02 Individual client is under 18 on registration_date",
        individual & dob.notna() & registered.notna() & age.lt(18),
        df, "date_of_birth",
        "An underage registration date is not a valid account opening.",
    )

    # check each retirement account for rule BR-03 (must be held by an Individual)
    add_finding_if_any_rows(
        findings, "consistency", "BR-03 Retirement account is not held by an Individual",
        client_rows & df["account_type"].eq("Retirement") & df["client_type"].fillna("").ne("Individual"),
        df, "account_type",
        "A retirement account on a firm client breaks the account-type rule.",
    )
    # check each margin account for rule BR-04 (must be Moderate or Aggressive)
    add_finding_if_any_rows(
        findings, "consistency", "BR-04 Margin account is not Moderate or Aggressive",
        client_rows & df["account_type"].eq("Margin") & ~is_blank_cell(df["risk_profile"]) & ~df["risk_profile"].isin(["Moderate", "Aggressive"]),
        df, "risk_profile",
        "A margin account with the wrong risk profile is outside the credit rule.",
    )

    # check each KYC review date for rule BR-05 (must be within 1095 days of the snapshot as set in KYC_DAYS)
    review = pd.to_datetime(df["kyc_review_date"], format="%Y-%m-%d", errors="coerce")
    verified = client_rows & df["kyc_status"].eq("Verified") & review.notna()
    outside = verified & ((as_of - review).dt.days.gt(KYC_DAYS) | review.gt(as_of)) # outside is rows where the KYC review date is more than 1095 days before or after the snapshot date (violating the rule BR-05)
    add_finding_if_any_rows(
        findings, "timeliness", "BR-05 Verified KYC review is not within 1095 days of the snapshot",
        outside, df, "kyc_review_date",
        "A Verified status older than three years, or dated after the snapshot, is not current.",
    )

    # registration date, DoB, KYC review date, last login date, and snapshot date MUST happen before the snapshot date as of BR-05
    for column in ("registration_date", "date_of_birth", "kyc_review_date", "digital.last_login_date", "snapshot_date"):
        if column not in df.columns:
            continue
        parsed = pd.to_datetime(df[column], format="%Y-%m-%d", errors="coerce")
        scope = client_rows if column in {"registration_date", "date_of_birth", "kyc_review_date"} else missing_as_false(df["_merge"].ne("left_only"))
        add_finding_if_any_rows(
            findings, "timeliness", f"{column} is after the snapshot date {schema.as_of_date}",
            scope & parsed.gt(as_of), df, column, # scope and parse > as of date (snapshot date)
            "A date after 30 November 2026 cannot have happened yet in this extract.",
        )
    # check to see if any pending accounts have a portfolio value other than 0.00 (values that are legitimate are 0.00 as stated in section 7 data_description.md)
    if "account_status" in df.columns:
        value = pd.to_numeric(df["portfolio_value_usd"], errors="coerce")
        add_finding_if_any_rows(
            findings, "accuracy", "Pending account portfolio is not 0.00",
            client_rows & df["account_status"].eq("Pending") & value.notna() & value.ne(0),
            df, "portfolio_value_usd",
            "A pending account should still be opening, with no market value.",
        )

    return findings
