"""Run the profiling pipeline."""

from pathlib import Path

from jproperties import Properties

from load import load_client_and_activity_records, load_schema, merge_df
from models import Finding, LoadedTable
from profile import profile
from report import report
from validate import validate

config_properties = Properties()
with open("config.properties", "rb") as config_file:
    config_properties.load(config_file)


def _load(label: str, path: Path) -> LoadedTable | None:
    """Load one input, or print a clear message and return None when the file cannot be read."""
    try:
        return load_client_and_activity_records(path)
    except (FileNotFoundError, ValueError, OSError) as error:
        print(f"Cannot load {label}: {error}")
        return None


def main() -> None:
    """Load the CSV and JSON, merge them, profile, validate, and write the report.

    Paths come from config.properties. Unreadable CSV rows are counted in the report.

    Returns:
        None
    """
    csv_path = Path(config_properties.get("csv_path").data)
    json_path = Path(config_properties.get("json_path").data)
    schema_path = Path(config_properties.get("schema_path").data)

    loaded = _load("client records", csv_path)
    if loaded is None:
        return
    clients = loaded.frame
    bad_rows = loaded.bad_rows

    activity_loaded = _load("account activity", json_path)
    if activity_loaded is None:
        return
    activity = activity_loaded.frame

    try:
        schema = load_schema(schema_path)
    except (FileNotFoundError, ValueError, OSError) as error:
        print(f"Cannot load schema: {error}")
        return

    merged = merge_df(clients, activity)
    profiled = profile(clients, activity, merged, schema)
    findings: list[Finding] = profiled.findings + validate(merged, schema)
    if bad_rows:
        first_row = bad_rows[0]
        findings.append(Finding(
            dimension="validity",
            title="Client rows that could not be loaded",
            count=len(bad_rows),
            example=",".join(first_row),
            impact="These rows never entered the merge, so the client count is short.",
        ))

    written = report(profiled, findings, bad_rows)
    print(f"Report path = {written}")


if __name__ == "__main__":
    main()
