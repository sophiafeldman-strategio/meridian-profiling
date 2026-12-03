# Meridian data profiling pipeline

This pipeline evaluates the quality of Meridian Capital Markets client data and account activity. It reads the raw data: client records and account activity, combines them in one data frame, and checks them against the Meridian schema and the business rules. Then it outputs a file, grouping every finding under one of the five quality data dimensions: completeness, consistency, accuracy, timeliness, and validity.

Data collected on snapshot date: 11/30/2026

## Report Output

`main.py` outputs a report at `output/data_quality_report.md`, with:

- **Summary**: client and activity rows read, rows that could not be loaded (listed by client id), clients with no activity, activity with no client, the share of each of those gaps, and the match rate.
- **Blanks**: for each column, blanks the Data Description says are normal (for example, no phone number) and blanks that are a problem.
- **Value ranges**: the smallest and largest value of each numeric column.
- **One table per dimension**: each finding with a count, its share of the rows it was checked against, an example row, and what it means for Meridian.
- **Recommendations**: the three findings that affect the most rows, plus client ids that point at two different clients.

Problem rows are flagged, no changes to the data are made

## What it checks
The dimensions are evaluatd based on the six business rules provided by Meridian Capital Markets.

| ID | Rule |
| --- | --- |
| BR-01 | `country` must belong to `region` |
| BR-02 | Individual clients must be at least 18 years old on `registration_date` |
| BR-03 | `Retirement` accounts may only be held by Individual clients |
| BR-04 | `Margin` accounts require a `risk_profile` of Moderate or Aggressive |
| BR-05 | A Verified KYC status is only valid if `kyc_review_date` is within 1,095 days of the snapshot date |
| BR-06 | `client_id` must be unique across the file |

| Dimension | Examples of what is checked |
| --- | --- |
| Completeness | Unexpected blanks, clients with no activity recorded; no client record, activity recorded |
| Consistency | Duplicate client ids (exact copies and conflicting rows); country not in its region (BR-01); Retirement accounts on non-Individual clients (BR-03); Margin accounts whose risk profile is not Moderate or Aggressive (BR-04) |
| Accuracy | Negative balances or counts; Individual clients under 18 at registration (BR-02) |
| Timeliness | Verified KYC reviews older than 1,095 days (BR-05); dates after the snapshot date |
| Validity | Dates not in YYYY-MM-DD; values that are not numbers; values outside the allowed lists; ids, emails and phones that do not match the schema; rows that could not be loaded |

## Needed by Pipeline

Obtain data and place in /data

Files needed:
`meridian_client_records.csv` : client information with client_id as identifier 
`meridian_account_activity.json` : account activity based on client_id
`meridian_relationship_managers.csv` : list of relationship managers with ids, 


## To Run

```bash
python -m venv .env
source .env/bin/activate
pip install -r requirements.txt
python src/main.py
```
Check for output file after running for Report

# Author
Sophia Feldman
Organization: Meridian capital markets