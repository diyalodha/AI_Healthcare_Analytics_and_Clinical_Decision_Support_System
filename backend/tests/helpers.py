"""Stand-ins shared by the tests."""

from contextlib import contextmanager

from backend.app.auth import Audit, CurrentUser


def make_user(role, doctor_id=None, must_change_password=False,
              patient_id=None):
    return CurrentUser(
        user_id="22222222-2222-4222-8222-222222222222",
        username="tester", full_name="Test User", role=role,
        doctor_id=doctor_id, must_change_password=must_change_password,
        can_view_patients=role in ("Doctor", "Nurse"),
        can_manage_users=role == "Admin",
        can_view_risks=role in ("Doctor", "Nurse"),
        can_review_risks=role == "Doctor", patient_id=patient_id,
    )


class RecordingAudit(Audit):
    """Keeps entries in memory instead of the database."""

    def __init__(self):
        self.ip_address = None
        self.entries = []

    def record(self, action, module, description, user=None, **details):
        self.entries.append((action, description,
                             details.get("success", True)))


class FakeDatabase:
    """Records queries; contains no records."""

    def __init__(self, error=None):
        self.error = error
        self.queries = []

    def fetch_all(self, sql, params=()):
        if self.error:
            raise self.error
        self.queries.append((sql, params))
        return []

    def fetch_one(self, sql, params=()):
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_page(self, columns, source, order_by, params, page, page_size,
                   hint=""):
        self.fetch_all(source, params)
        return {"items": [], "total": 0, "page": page,
                "page_size": page_size}

    @contextmanager
    def transaction(self):
        raise AssertionError("This test must not change anything.")
        yield
