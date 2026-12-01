import pandas as pd
from pathlib import Path
import json


def load_client_records(file_path: Path) -> pd.DataFrame:
    """Load a CSV or JSON file into a pandas DataFrame.
    For a JSON file, the nested data is flattened into a list of dictionaries.
    args: file_path: Path
        csv or json file type
    returns: pandas dataframe
    """
    match file_path.suffix.lower():
        case '.csv':
            return pd.read_csv(file_path)
        case '.json':
            df = (pd.read_json(file_path)).flatten_json()
            return df
        case _:
            raise Exception (f"Invalid file type: {file_path.suffix.lower()} from Path: {file_path}, needs JSON or CSV as input") # not needed but good to have 


def load_schema_dict(file_path: Path) -> dict:
    """Load a JSON schema file into a dictionary for validation step"""
    with open(file_path, 'r') as file:
        schema =json.load(file)
        return schema

import pandas as pd


def concat_df(DfList: list[pd.DataFrame]) -> pd.DataFrame:
    
    """ Transforms the data by concatenating the dataframes
    args: List 
        list of pandas dataframes
    returns: df_concat
    """
    print(f"Concatenating {len(DfList)} dataframes")
    return pd.concat(DfList, ignore_index=True) # ascending index order


