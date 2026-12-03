from pathlib import Path

from jproperties import Properties

from load import load_client_and_activity_records, load_schema_dict, merge_df
from profile import profile
from report import report
from validate import validate

config_properties = Properties()
with open("config.properties", "rb") as config_file:
    config_properties.load(config_file)


def _load(label: str, path: Path):
    """Load one input, or print a clear message and stop."""
    try:
        return load_client_and_activity_records(path)
    except (FileNotFoundError, ValueError, OSError) as error:
        print(f"Cannot load {label}: {error}")
        return None


def main():
    """Load the CSV and JSON, merge them, profile, validate, and write the report.

    Paths come from config.properties. Unreadable CSV rows are counted in the report.
    """
    csv_path = Path(config_properties.get("csv_path").data)
    json_path = Path(config_properties.get("json_path").data)
    schema_path = Path(config_properties.get("schema_path").data)

    loaded = _load("client records", csv_path)
    if loaded is None:
        return
    clients, bad_rows = loaded

    activity = _load("account activity", json_path)
    if activity is None:
        return

    try:
        schema = load_schema_dict(schema_path)
    except (FileNotFoundError, ValueError, OSError) as error:
        print(f"Cannot load schema: {error}")
        return

    merged = merge_df(clients, activity)
    profiled = profile(clients, activity, merged, schema)
    findings = profiled["findings"] + validate(merged, schema)
    if bad_rows:
        findings.append({
            "dimension": "validity",
            "title": "Client rows that could not be loaded",
            "count": len(bad_rows),
            "example": ",".join(str(field) for field in bad_rows[0]) if isinstance(bad_rows[0], list) else str(bad_rows[0]),
            "impact": "These rows never entered the merge, so the client count is short.",
        })

    written = report(profiled, findings, bad_rows)
    print(f"Report path = {written}")


if __name__ == "__main__":
    main()
