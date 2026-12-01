# validate the data against the schema to ensure it was loaded correctly
from pathlib import Path
import pandas as pd


# ----------
schema_path = Path('data/client_records_schema.json')

def check_against_schema(df:pd.DataFrame, schema:dict) -> bool:
    """Validate the client records df against the schema to ensure it was loaded correctly
    Args: df:pd.DataFrame, schema:dict
    Returns: bool True if the data matches the schema, False otherwise
    """
    schema_column_list = [field['name'] for field in schema['fields']]
    for schema_name, csv_name in zip(schema_column_list, df.columns):
        if schema_name != csv_name:
            print(f'Column {schema_name} in schema does not match column {csv_name} in data')
            return False
        else:
            print(f'Column {schema_name} in schema matches column {csv_name} in data')
    return True

