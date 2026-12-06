"""
models.py - the three roles as Python classes (Object-Oriented Programming).
Flask-Login needs a "user object"; each role gets its own class.
The base class says NO to every case (deny by default); each role switches on only
what it needs. The account data still comes from that role's own database file.
"""
from flask_login import UserMixin


class Account(UserMixin):
    role = None
    table = None

    def __init__(self, row):
        self._id = row["id"]
        self.username = row["username"]
        self.full_name = row["full_name"]
        self.email = row["email"]
        self.password_hash = row["password_hash"]
        # students have no 2-step login column, staff do
        self.totp_enabled = "totp_enabled" in row.keys() and bool(row["totp_enabled"])

    @property
    def id(self):                                     # read-only: nobody can do account.id = 5
        return self._id

    def get_id(self):
        """Flask-Login stores this in the session. 'adviser:3' says WHICH file to read next time."""
        return f"{self.role}:{self.id}"

    def can_view_case(self, case):
        return False                                  # deny by default

    def can_change_case(self, case):
        return False


class Student(Account):
    role, table = "student", "students"
    def __init__(self, row):
        super().__init__(row)
        self.active = bool(row["active"])

    @property
    def is_active(self):
        """A student deactivated by the service manager cannot log in, and an open session ends."""
        return self.active

    def can_view_case(self, case):
        return case["student_id"] == self.id          # own cases only

    def can_change_case(self, case):
        # A student may edit a request only until an adviser picks it up
        return (self.can_view_case(case) and case["status"] == "Open"
                and case["adviser_id"] is None and not case["archived"])


class Adviser(Account):
    role, table = "adviser", "advisers"

    def __init__(self, row):
        super().__init__(row)
        self.specialism = row["specialism"]
        self.active = bool(row["active"])
        self.must_change_password = bool(row["must_change_password"])   # temporary password?

    @property
    def is_active(self):
        """Flask-Login refuses inactive accounts: a deactivated adviser cannot log in."""
        return self.active

    def can_view_case(self, case):
        in_my_queue = (case["adviser_id"] is None and case["category"] == self.specialism
                       and not case["archived"])
        return in_my_queue or self.can_change_case(case)

    def can_change_case(self, case):
        return case["adviser_id"] == self.id          # need-to-know: only the assigned adviser


class Admin(Account):
    role, table = "admin", "admins"                   # never reads case text: inherits "no"


ROLE_CLASSES = {"student": Student, "adviser": Adviser, "admin": Admin}
