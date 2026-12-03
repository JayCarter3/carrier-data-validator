"""
Carrier Data Validator

Checks an incoming agent file from an insurance carrier for data quality
problems, compares it to the previous file to find what changed, and writes
exception reports you can hand to whoever needs to fix the data.

Usage:
    python validate.py
    python validate.py --current data/carrier_file_current.csv --previous data/carrier_file_previous.csv
"""

import argparse
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Validation rules
# ---------------------------------------------------------------------------

REQUIRED_COLUMNS = [
    "npn",
    "first_name",
    "last_name",
    "state",
    "plan_type",
    "plan_year",
    "appointment_status",
    "effective_date",
]

# A record is identified by the agent, the state and the plan type.
KEY_COLUMNS = ["npn", "state", "plan_type"]

VALID_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS",
    "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "DC",
}

VALID_PLAN_TYPES = {"MAPD", "PDP", "MA", "Medigap", "DSNP"}
VALID_STATUSES = {"Active", "Terminated", "Pending"}
MIN_PLAN_YEAR, MAX_PLAN_YEAR = 2020, 2030


# ---------------------------------------------------------------------------
# Loading and cleaning
# ---------------------------------------------------------------------------

def load_file(path):
    """Read a CSV as text so nothing gets silently converted, then trim it."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = [c.strip().lower() for c in df.columns]

    for col in df.columns:
        df[col] = df[col].str.strip().str.replace('"', "", regex=False)

    # Row numbers that match the file (row 1 is the header).
    df["row_number"] = range(2, len(df) + 2)
    return df


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def add_errors(errors, rows, field, rule):
    """Record one exception for each row in `rows` that broke a rule."""
    for _, row in rows.iterrows():
        errors.append({
            "row_number": row["row_number"],
            "npn": row.get("npn", ""),
            "field": field,
            "value": row.get(field, ""),
            "rule": rule,
        })


def validate(df):
    """Run every rule against the file and return a table of exceptions."""
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"File is missing required columns: {missing_cols}")

    errors = []

    # 1. Required fields can't be blank.
    for col in REQUIRED_COLUMNS:
        add_errors(errors, df[df[col] == ""], col, "Required field is blank")

    filled = lambda col: df[df[col] != ""]

    # 2. NPN must be 1 to 10 digits.
    npn = filled("npn")
    add_errors(errors, npn[~npn["npn"].str.fullmatch(r"\d{1,10}")],
               "npn", "NPN must be 1-10 digits")

    # 3. State must be a real two-letter code.
    state = filled("state")
    add_errors(errors, state[~state["state"].str.upper().isin(VALID_STATES)],
               "state", "Invalid state code")

    # 4. Plan type must be one we support.
    plan = filled("plan_type")
    add_errors(errors, plan[~plan["plan_type"].isin(VALID_PLAN_TYPES)],
               "plan_type", "Unknown plan type")

    # 5. Plan year must be a number in a sensible range.
    year = filled("plan_year")
    year_num = pd.to_numeric(year["plan_year"], errors="coerce")
    bad_year = year_num.isna() | (year_num < MIN_PLAN_YEAR) | (year_num > MAX_PLAN_YEAR)
    add_errors(errors, year[bad_year], "plan_year",
               f"Plan year must be {MIN_PLAN_YEAR}-{MAX_PLAN_YEAR}")

    # 6. Appointment status must be a known value.
    status = filled("appointment_status")
    add_errors(errors, status[~status["appointment_status"].isin(VALID_STATUSES)],
               "appointment_status", "Unknown appointment status")

    # 7. Effective date must be a real date.
    dates = filled("effective_date")
    parsed = pd.to_datetime(dates["effective_date"], format="%Y-%m-%d", errors="coerce")
    add_errors(errors, dates[parsed.isna()], "effective_date",
               "Invalid date (expected YYYY-MM-DD)")

    # 8. The same agent/state/plan type shouldn't appear twice.
    dupes = df[df.duplicated(subset=KEY_COLUMNS, keep="first")]
    add_errors(errors, dupes, "npn", "Duplicate record (same NPN, state and plan type)")

    columns = ["row_number", "npn", "field", "value", "rule"]
    return pd.DataFrame(errors, columns=columns).sort_values(["row_number", "field"])


# ---------------------------------------------------------------------------
# Reconciliation against the previous file
# ---------------------------------------------------------------------------

def reconcile(current, previous):
    """Compare two files and list records that were added, dropped or changed."""
    compare_cols = [c for c in REQUIRED_COLUMNS if c not in KEY_COLUMNS]

    cur = current.drop_duplicates(subset=KEY_COLUMNS).set_index(KEY_COLUMNS)
    prev = previous.drop_duplicates(subset=KEY_COLUMNS).set_index(KEY_COLUMNS)

    changes = []

    for key in cur.index.difference(prev.index):
        changes.append({"npn": key[0], "state": key[1], "plan_type": key[2],
                        "change": "New record", "field": "", "old_value": "", "new_value": ""})

    for key in prev.index.difference(cur.index):
        changes.append({"npn": key[0], "state": key[1], "plan_type": key[2],
                        "change": "Missing from current file", "field": "",
                        "old_value": "", "new_value": ""})

    for key in cur.index.intersection(prev.index):
        for col in compare_cols:
            old, new = prev.at[key, col], cur.at[key, col]
            if old != new:
                changes.append({"npn": key[0], "state": key[1], "plan_type": key[2],
                                "change": "Value changed", "field": col,
                                "old_value": old, "new_value": new})

    columns = ["npn", "state", "plan_type", "change", "field", "old_value", "new_value"]
    return pd.DataFrame(changes, columns=columns).sort_values(["change", "npn"])


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Validate and reconcile a carrier agent file.")
    parser.add_argument("--current", default="data/carrier_file_current.csv",
                        help="The new file to check")
    parser.add_argument("--previous", default="data/carrier_file_previous.csv",
                        help="The last file you received, for comparison")
    parser.add_argument("--output-dir", default="output",
                        help="Folder for the exception reports")
    args = parser.parse_args()

    current = load_file(args.current)
    previous = load_file(args.previous)

    exceptions = validate(current)
    changes = reconcile(current, previous)

    out = Path(args.output_dir)
    out.mkdir(exist_ok=True)
    exceptions.to_csv(out / "exceptions.csv", index=False)
    changes.to_csv(out / "changes.csv", index=False)

    bad_rows = exceptions["row_number"].nunique()
    print(f"\nChecked {len(current)} rows from {args.current}")
    print(f"  Clean rows:          {len(current) - bad_rows}")
    print(f"  Rows with errors:    {bad_rows}")
    print(f"  Total exceptions:    {len(exceptions)}")

    if not exceptions.empty:
        print("\nExceptions by rule:")
        for rule, count in exceptions["rule"].value_counts().items():
            print(f"  {count:>3}  {rule}")

    print(f"\nCompared to {args.previous}:")
    for change, count in changes["change"].value_counts().items():
        print(f"  {count:>3}  {change}")

    print(f"\nReports saved to {out / 'exceptions.csv'} and {out / 'changes.csv'}\n")


if __name__ == "__main__":
    main()
