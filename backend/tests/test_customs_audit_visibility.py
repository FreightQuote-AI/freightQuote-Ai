from datetime import datetime, timezone
from types import SimpleNamespace

from app.api.v1.customs import _history_entry


def test_internal_document_notes_are_visible_only_in_admin_audit_history():
    entry = SimpleNamespace(
        id="audit-1", action="DOCUMENT_APPROVED", actor_email="admin@example.test", actor_role="ADMIN",
        previous_value_json=None,
        new_value_json={"review_status": "APPROVED", "internal_review_notes": "Check the reverse scan."},
        notes="", document_id="doc-1", created_at=datetime.now(timezone.utc),
    )
    customer_view = _history_entry(entry)
    admin_view = _history_entry(entry, include_internal=True)
    assert "internal_review_notes" not in customer_view["current"]
    assert admin_view["current"]["internal_review_notes"] == "Check the reverse scan."
    assert customer_view["notes"] is None


def test_customer_history_does_not_expose_internal_clearance_notes():
    entry = SimpleNamespace(
        id="audit-2", action="CLEARANCE_APPROVED", actor_email="admin@example.test", actor_role="ADMIN",
        previous_value_json=None, new_value_json={"decision": "APPROVED"},
        notes="Internal triage note", document_id=None, created_at=datetime.now(timezone.utc),
    )
    assert _history_entry(entry)["notes"] is None
    assert _history_entry(entry, include_internal=True)["notes"] == "Internal triage note"
