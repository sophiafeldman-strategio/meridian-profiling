from load import load_client_and_activity_records, load_schema_dict
from pathlib import Path
from load import merge_df
from profile import REFERENCE_PATH, write_summary_stats
from jproperties import Properties
from validate import check_against_schema
import pandas as pd

# function outline:load, validate, profile, report
# --------loads the client records CSV and the account activity JSON, combines them ---------

# -------------- load the csv and json paths from config.properties ----------------------
config_properties = Properties()
with open('config.properties', 'rb') as config_file:
    config_properties.load(config_file)

def main():
    """ load data from the csv and json files (meridian_client_records.csv and meridian_account_activity.json)
    Args: None
    Returns: df_csv: pandas dataframe, 
    df_json: pandas dataframe, 
    schema: dictionary
    """
# -------------- load the data from the csv and json files (from config.properties)--------------
    csv_path = Path(config_properties.get('csv_path').data)
    json_path = Path(config_properties.get('json_path').data)
    schema_path = Path(config_properties.get('schema_path').data)
    try:
        df_csv = load_client_and_activity_records(csv_path)
    except Exception as e:
        print(f"Error loading file, invalid or does not exist: {e.__traceback__}")
        return
    try:
        df_json = load_client_and_activity_records(json_path)
    except Exception as e:
        print(f"Error loading file, invalid or does not exist: {e.__traceback__}")
        return
    try:
        schema = load_schema_dict(schema_path)  
    except Exception as e:
        print(f"Error loading schema file, invalid or does not exist: {e.__traceback__}")
        return

# ------------- TO DO add helper function to print info ----------

# ------------- unpack the csv and the bad rows for the check_against_schema function ---------
    df_csv, bad_rows = load_client_and_activity_records(csv_path)

# -------------- validate the data against the schema (has error printing in validate.py ------------------------
    if not check_against_schema(df_csv, schema):
        return

# ------------- add a merge on id ----------------------------
    df = merge_df(df_csv, df_json)
# -------------- generate the summary statstistics file and print output file path --------------
    #summary_stats_path = write_summary_stats(df, REFERENCE_PATH)
    #print(f' Report path = {summary_stats_path}')

        
if __name__ == "__main__":
    main()