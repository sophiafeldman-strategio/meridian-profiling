"""Read the client file, the activity file, and the schema."""

import json
from pathlib import Path

import pandas as pd

from models import ClientSchema, LoadedTable, RegionCountries, SchemaField


def load_client_and_activity_records(file_path: Path) -> LoadedTable:
    """Load a client CSV or an account-activity JSON file.

    CSV columns are read as text. A row Pandas cannot parse is kept in a list
    and left out of the frame. JSON records are flattened. A JSON file has no bad rows.

    Args:
        file_path (Path): Path to a .csv or .json file.
    Returns:
        LoadedTable: The table, and any CSV rows Pandas could not parse.
    Raises:
        FileNotFoundError: The file is missing.
        ValueError: The file is not readable CSV or JSON.
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"Cannot read {file_path}. The file is missing.")

    if file_path.suffix.lower() == ".csv":
        bad_rows: list[list[str]] = []
        frame = pd.read_csv(file_path, dtype="string", engine="python", on_bad_lines=bad_rows.append)
        return LoadedTable(frame=frame, bad_rows=bad_rows)

    if file_path.suffix.lower() == ".json":
        try:
            with open(file_path) as file:
                records: object = json.load(file)
        except json.JSONDecodeError:
            raise ValueError(f"Cannot read {file_path}. The JSON is not valid.")
        if not isinstance(records, list):
            raise ValueError(f"Cannot read {file_path}. Expected a list of activity records.")
        return LoadedTable(frame=pd.json_normalize(records), bad_rows=[])

    raise ValueError(f"Cannot read {file_path}. Expected a .csv or .json file.")


def load_schema(file_path: Path) -> ClientSchema:
    """Load the client-records schema JSON.

    Only the parts the pipeline uses are kept: the snapshot date, each field's
    name, pattern, allowed values and rules, and the BR-01 regions.
    Walks the JSON file and keeps what the pipeline uses: 4 things per column: name, pattern, allowed values and rules.

    Args:
        file_path (Path): Path to client_records_schema.json.
    Returns:
        ClientSchema: The snapshot date, the fields, and the countries in each region.
    Raises:
        FileNotFoundError: The file is missing.
        ValueError: The file is not the expected schema JSON.
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"Cannot read {file_path}. The file is missing.")
    try:
        # raw is the JSON as plain dicts and lists. It becomes dataclasses here and goes no further.
        with open(file_path) as file:
            raw = json.load(file)
        fields = [
            # for each column in JSON client_records_schema.json, create a SchemaField dataclass with the name, pattern, allowed values and rules
            SchemaField(
                name=field["name"],
                pattern=field.get("pattern"),
                allowed_values=field.get("allowed_values", []),
                rules=field.get("rules", []),
            )
            for field in raw["fields"]
        ]
        # using the BR-01 business rule, create a list of RegionCountries dataclass with the region and countries
        br_01 = next(rule for rule in raw["business_rules"] if rule["id"] == "BR-01")
        regions = [
            RegionCountries(region=region, countries=countries)
            for region, countries in br_01["region_countries"].items()
        ]
        # returns the ClientSchema dataclass with the snapshot date, the fields, and the countries in each region
        return ClientSchema(as_of_date=raw["as_of_date"], fields=fields, region_countries=regions)
    except json.JSONDecodeError:
        raise ValueError(f"Cannot read {file_path}. The JSON is not valid.")
    except (KeyError, TypeError, AttributeError, StopIteration):
        # Error if the schema file is missing as_of_date, fields, or business_rules
        raise ValueError(f"Cannot read {file_path}. It is not the client-records schema.")


def merge_df(df_csv: pd.DataFrame, df_json: pd.DataFrame) -> pd.DataFrame:
    """Outer-merge client records and account activity on client_id.

    Args:
        df_csv (pd.DataFrame): Client records.
        df_json (pd.DataFrame): Flattened account activity.
    Returns:
        pd.DataFrame: The merged frame, with a _merge column.
    """
    return pd.merge(df_csv, df_json, on="client_id", how="outer", indicator=True)
