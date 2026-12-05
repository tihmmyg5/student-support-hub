"""
stats.py - service statistics for the service manager (optional Milestone 8).
pandas reads casework.db and counts cases by category and status.
Small numbers are hidden ("<3") so no individual student can be identified.
"""
import pandas as pd

import db

SMALL_NUMBER = 3


def case_counts():
    """A table: one row per category, one column per status, counts under 3 shown as '<3'."""
    cases = pd.read_sql_query("SELECT category, status FROM cases", db.get_db("casework"))
    if cases.empty:
        return None
    table = pd.crosstab(cases["category"], cases["status"])
    return table.astype(object).where(table >= SMALL_NUMBER, f"<{SMALL_NUMBER}")
