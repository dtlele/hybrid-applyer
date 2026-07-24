"""Tests for the form filler profile matching heuristic."""

from __future__ import annotations

import pytest

from src.form_filler.smart_filler import SmartFormFiller
from src.profile.user_data import Profile


def _build_filler() -> SmartFormFiller:
    # We don't need a real browser for this test — only the helper
    class _Stub:
        pass

    f = SmartFormFiller(browser=_Stub(), kb=None, cascade=None)  # type: ignore[arg-type]
    return f


def test_match_email_field() -> None:
    f = _build_filler()
    p = Profile(email="mauro@example.com", phone="+39 333")
    assert f._match_profile("email address", p) == "mauro@example.com"
    assert f._match_profile("Email", p) == "mauro@example.com"


def test_match_phone_field() -> None:
    f = _build_filler()
    p = Profile(phone="+39 333 1234567")
    assert f._match_profile("Phone number", p) == "+39 333 1234567"
    assert f._match_profile("Cellulare", p) == "+39 333 1234567"


def test_match_returns_none_when_field_missing() -> None:
    f = _build_filler()
    p = Profile()
    assert f._match_profile("github profile", p) is None


def test_field_selector_prefers_id() -> None:
    f = _build_filler()
    field = {"id": "email-1", "name": "email"}
    assert f._field_selector(field) == "#email-1"


def test_field_selector_falls_back_to_name() -> None:
    f = _build_filler()
    field = {"id": "", "name": "email", "idx": 2}
    assert f._field_selector(field) == '[name="email"]'
