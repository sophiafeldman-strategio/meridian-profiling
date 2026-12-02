import pandas as pd
from pathlib import Path
import json


def load_client_and_activity_records(file_path: Path) -> pd.DataFrame:
    """Load a CSV or JSON file into a pandas DataFrame.
    For a JSON file, the nested data is flattened into a list of dictionaries.
    args: file_path: Path
        csv or json file type
    returns: pandas dataframe
    """
    match file_path.suffix.lower():
        case '.csv':
            return pd.read_csv(file_path, dtype='string', engine='python', on_bad_lines=record_bad_line), bad_rows
        case '.json':
            with open(file_path) as file:
                records = json.load(file)
                df = pd.json_normalize(records)
            return df
        case _:
            raise Exception (f"Invalid file type: {file_path.suffix.lower()} from Path: {file_path}, needs JSON or CSV as input")

def load_schema_dict(file_path: Path) -> dict:
    """Load a JSON schema file into a dictionary for validation step"""
    with open(file_path, 'r') as file:
        schema =json.load(file)
        return schema

def merge_df(df_csv: pd.DataFrame, df_json: pd.DataFrame) -> pd.DataFrame:
    """Merge the two dataframes on the client_id column
    Args: df_csv: pandas dataframe, df_json: pandas dataframe
    Returns: pandas dataframe
    """
    df = pd.merge(df_csv, df_json, on="client_id", how="outer", indicator=True)
    print(f' New df shape is: {df.shape}')
    return df


bad_rows = []

def record_bad_line(bad_line):
    bad_rows.append(bad_line)
    return None

