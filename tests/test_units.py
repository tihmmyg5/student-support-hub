"""Unit tests written with unittest (module Week 9). pytest runs them too.
Run on their own with:  python -m unittest discover -s tests -p "test_units.py"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import audit                                                    # noqa: E402
from auth import generate_temporary_password, password_problems  # noqa: E402
from models import ROLE_CLASSES, Admin, Adviser, Student        # noqa: E402

CASE = {"id": 7, "student_id": 1, "adviser_id": None, "category": "Wellbeing",
        "status": "Open", "archived": 0}


def row(**fields):
    """A fake database row: just the columns the classes read."""
    base = {"email": "x@example.ac.uk", "password_hash": "x", "totp_enabled": 0, "active": 1,
            "must_change_password": 0}
    return dict(base, **fields)


class PasswordPolicyTests(unittest.TestCase):
    def test_strong_password_has_no_problems(self):
        self.assertEqual(password_problems("Correct-Horse-42", "amara"), [])

    def test_short_password_is_refused(self):
        self.assertIn("Password must be at least 12 characters (a few words work well).", password_problems("Ab1", "amara"))

    def test_common_passwords_and_their_variants_are_refused(self):
        self.assertTrue(password_problems("qwertyuiop123", "amara"))
        self.assertTrue(password_problems("Password2026!", "amara"))       # common word + digits

    def test_passphrase_without_symbols_or_digits_is_accepted(self):
        self.assertEqual(password_problems("seaside lamp tuesday", "amara"), [])

    def test_service_name_is_refused(self):
        self.assertTrue(password_problems("StudentSupportHub-99", "amara"))

    def test_generated_temporary_password_meets_the_policy(self):
        password = generate_temporary_password()
        self.assertEqual(len(password), 16)
        self.assertEqual(password_problems(password, "maria"), [])
        self.assertNotEqual(password, generate_temporary_password())     # random every time

    def test_password_containing_username_is_refused(self):
        self.assertIn("Password must not contain your username.", password_problems("Amara-is-great-1", "amara"))


class RoleClassTests(unittest.TestCase):
    def setUp(self):
        self.owner = Student(row(**{"id": 1, "username": "amara", "full_name": "Amara Obi"}))
        self.other = Student(row(**{"id": 2, "username": "ben", "full_name": "Ben Ade"}))
        self.wellbeing = Adviser(row(**{"id": 5, "username": "maria", "full_name": "Maria Smith", "specialism": "Wellbeing"}))
        self.financial = Adviser(row(**{"id": 6, "username": "jamal", "full_name": "Jamal Khan", "specialism": "Financial"}))
        self.admin = Admin(row(**{"id": 9, "username": "grace", "full_name": "Grace Hall"}))

    def test_students_see_only_their_own_case(self):
        self.assertTrue(self.owner.can_view_case(CASE))
        self.assertFalse(self.other.can_view_case(CASE))

    def test_advisers_see_their_specialism_queue_only(self):
        self.assertTrue(self.wellbeing.can_view_case(CASE))
        self.assertFalse(self.financial.can_view_case(CASE))

    def test_only_the_assigned_adviser_can_change_a_case(self):
        self.assertFalse(self.wellbeing.can_change_case(CASE))
        self.assertTrue(self.wellbeing.can_change_case(dict(CASE, adviser_id=5)))

    def test_admin_is_denied_by_default(self):
        self.assertFalse(self.admin.can_view_case(CASE))
        self.assertFalse(self.admin.can_change_case(CASE))

    def test_id_is_read_only(self):
        with self.assertRaises(AttributeError):
            self.owner.id = 2

    def test_student_can_edit_only_until_an_adviser_takes_the_case(self):
        self.assertTrue(self.owner.can_change_case(CASE))
        self.assertFalse(self.owner.can_change_case(dict(CASE, adviser_id=5)))

    def test_deactivated_adviser_is_not_active(self):
        gone = Adviser(row(id=8, username="old", full_name="Old Adviser", specialism="Other", active=0))
        self.assertFalse(gone.is_active)                      # Flask-Login will refuse them

    def test_session_id_names_the_role(self):
        self.assertEqual(self.wellbeing.get_id(), "adviser:5")
        self.assertIs(ROLE_CLASSES["admin"], Admin)


class HashChainTests(unittest.TestCase):
    def test_changing_any_value_changes_the_hash(self):
        original = audit._row_hash("GENESIS", "2026-11-03T10:00:00+00:00", "student", 1, "login", "student:1")
        edited = audit._row_hash("GENESIS", "2026-11-03T10:00:00+00:00", "student", 1, "login", "student:2")
        self.assertNotEqual(original, edited)
        self.assertEqual(len(original), 64)                    # SHA-256 in hex


if __name__ == "__main__":
    unittest.main()
