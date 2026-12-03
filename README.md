# Carrier Data Validator

A Python tool that checks incoming insurance carrier files for data quality problems, compares each file to the previous one, and writes exception reports for remediation.

I built it to model a problem I handle in my job: carriers send agent compliance files (licensing, appointments, plan types by state), and bad data has to be caught and traced before it loads.

## What it does

1. **Validates** every row in the new file against business rules:
   - Required fields are filled in
   - NPN is 1–10 digits
   - State is a valid two-letter code
   - Plan type and appointment status are known values
   - Plan year is in a sensible range
   - Effective date is a real date in `YYYY-MM-DD` format
   - No duplicate records for the same agent, state and plan type
2. **Reconciles** the new file against the previous one and flags records that were **added**, **dropped**, or had a **value change** (for example, an agent going from Active to Terminated).
3. **Writes two reports** to the `output` folder:
   - `exceptions.csv`: every rule violation, with the row number, field, bad value and rule
   - `changes.csv`: every difference between the two files

It also cleans the data as it loads, trimming stray spaces and quotes, so formatting noise doesn't show up as false errors.

## How to run

Requires Python 3.9 or newer.

```bash
pip install -r requirements.txt

# Run on the included sample files
python validate.py

# Run on your own files
python validate.py --current new_file.csv --previous last_file.csv --output-dir reports
```

## Example output

```
Checked 18 rows from data/carrier_file_current.csv
  Clean rows:          10
  Rows with errors:    8
  Total exceptions:    8

Exceptions by rule:
    1  NPN must be 1-10 digits
    1  Required field is blank
    1  Invalid state code
    1  Unknown plan type
    1  Plan year must be 2020-2030
    1  Unknown appointment status
    1  Invalid date (expected YYYY-MM-DD)
    1  Duplicate record (same NPN, state and plan type)

Compared to data/carrier_file_previous.csv:
    8  New record
    2  Value changed
    1  Missing from current file
```

`exceptions.csv`:

| row_number | npn | field | value | rule |
|---|---|---|---|---|
| 12 | 5566778A | npn | 5566778A | NPN must be 1-10 digits |
| 14 | 33445566 | state | XX | Invalid state code |
| 18 | 77889900 | effective_date | 11/25/2025 | Invalid date (expected YYYY-MM-DD) |

## Input format

Both files need these columns:

```
npn, first_name, last_name, state, plan_type, plan_year, appointment_status, effective_date
```

The files in `data/` are **made-up sample data** with errors planted on purpose to show each rule working.

## Tools used

- **pandas** for loading, cleaning, filtering and comparing data
- **argparse** for the command-line options
- **pathlib** for file paths

## What I learned

- Reading every column as text (`dtype=str`) so pandas doesn't silently change values like IDs
- Writing validation rules as reusable filters on a DataFrame
- Using index operations (`difference`, `intersection`) to reconcile two datasets by a composite key
- Producing output a non-technical person can act on

## Future ideas

- Load the rules from a config file so each carrier can have its own
- Write clean rows to a SQLite table and send rejected rows to a separate file
- Add unit tests with `pytest`
