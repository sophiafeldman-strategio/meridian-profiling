import json
from pathlib import Path

import pandas as pd


def load_client_and_activity_records(file_path: Path):
    """Load a client CSV or an account-activity JSON file.

    CSV columns are read as text. A row Pandas cannot parse is kept in a
    list and left out of the frame. JSON records are flattened.

    Args:
        file_path: Path to a .csv or .json file.
    Returns:
        CSV: (dataframe, unreadable rows). JSON: a dataframe.
    Raises:
        FileNotFoundError: The file is missing.
        ValueError: The file is not readable CSV or JSON.
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"Cannot read {file_path}. The file is missing.")

    if file_path.suffix.lower() == ".csv":
        bad_rows = []

        def record_bad_line(bad_line):
            """Keep one CSV row Pandas could not parse, and skip it."""
            bad_rows.append(bad_line)
            return None

        frame = pd.read_csv(file_path, dtype="string", engine="python", on_bad_lines=record_bad_line)
        return frame, bad_rows

    if file_path.suffix.lower() == ".json":
        try:
            with open(file_path) as file:
                records = json.load(file)
        except json.JSONDecodeError:
            raise ValueError(f"Cannot read {file_path}. The JSON is not valid.")
        if not isinstance(records, list):
            raise ValueError(f"Cannot read {file_path}. Expected a list of activity records.")
        return pd.json_normalize(records)

    raise ValueError(f"Cannot read {file_path}. Expected a .csv or .json file.")


def load_schema_dict(file_path: Path) -> dict:
    """Load the client-records schema JSON into a dictionary.

    Args:
        file_path: Path to client_records_schema.json.
    Returns:
        The schema dictionary.
    Raises:
        FileNotFoundError: The file is missing.
        ValueError: The file is not valid JSON.
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"Cannot read {file_path}. The file is missing.")
    try:
        with open(file_path) as file:
            return json.load(file)
    except json.JSONDecodeError:
        raise ValueError(f"Cannot read {file_path}. The JSON is not valid.")


def merge_df(df_csv: pd.DataFrame, df_json: pd.DataFrame) -> pd.DataFrame:
    """Outer-merge client records and account activity on client_id.

    Args:
        df_csv: Client records.
        df_json: Flattened account activity.
    Returns:
        The merged frame, with a _merge column.
    """
    return pd.merge(df_csv, df_json, on="client_id", how="outer", indicator=True)
