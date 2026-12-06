"""
stats.py - service statistics for the service manager (Milestone 7, SR18).
pandas reads the active cases in casework.db and counts them by category and status.
Small numbers are hidden ("<3") so no individual student can be identified.
"""
import pandas as pd

import db

SMALL_NUMBER = 3


def case_counts():
    """A table: one row per category, one column per status, counts under 3 shown as '<3'.
    Only active cases: requests a student withdrew (archived) are counted separately."""
    cases = pd.read_sql_query("SELECT category, status FROM cases WHERE archived = 0", db.get_db("casework"))
    if cases.empty:
        return None
    table = pd.crosstab(cases["category"], cases["status"])
    return table.astype(object).where(table >= SMALL_NUMBER, f"<{SMALL_NUMBER}")
