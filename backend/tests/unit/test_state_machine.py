# backend/tests/unit/test_state_machine.py
"""Unit tests verifying appointment state machine invariants."""
import pytest
from app.db.enums import AppointmentStatus as S
from app.modules.appointments.state_machine import (
    InvalidTransition,
    assert_transition,
    releases_slot,
)


def test_valid_clinical_lifecycle():
    assert_transition(S.REQUESTED, S.PENDING_CONFIRMATION)
    assert_transition(S.PENDING_CONFIRMATION, S.CONFIRMED)
    assert_transition(S.CONFIRMED, S.CHECKED_IN)
    assert_transition(S.CHECKED_IN, S.IN_CONSULTATION)
    assert_transition(S.IN_CONSULTATION, S.COMPLETED)


def test_terminal_states_cannot_transition():
    with pytest.raises(InvalidTransition):
        assert_transition(S.COMPLETED, S.CANCELLED)
    with pytest.raises(InvalidTransition):
        assert_transition(S.CANCELLED, S.CONFIRMED)


def test_releases_slot_detection():
    assert releases_slot(S.CONFIRMED, S.CANCELLED) is True
    assert releases_slot(S.PENDING_CONFIRMATION, S.EXPIRED) is True
    assert releases_slot(S.CONFIRMED, S.CHECKED_IN) is False