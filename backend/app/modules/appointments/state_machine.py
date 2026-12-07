"""Pure, dependency-free appointment state machine (shared by Pydantic validation, services and tests)."""
from app.db.enums import SLOT_BLOCKING_STATUSES, AppointmentStatus as S

TRANSITIONS: dict[S, frozenset[S]] = {
    S.REQUESTED: frozenset({S.PENDING_CONFIRMATION, S.REJECTED, S.CANCELLED, S.EXPIRED}),
    S.PENDING_CONFIRMATION: frozenset({S.CONFIRMED, S.REJECTED, S.CANCELLED, S.EXPIRED, S.RESCHEDULED}),
    S.CONFIRMED: frozenset({S.CHECKED_IN, S.CANCELLED, S.RESCHEDULED, S.NO_SHOW}),
    S.CHECKED_IN: frozenset({S.IN_CONSULTATION, S.CANCELLED, S.NO_SHOW}),
    S.IN_CONSULTATION: frozenset({S.COMPLETED}),
    S.COMPLETED: frozenset(),
    S.CANCELLED: frozenset(),
    S.RESCHEDULED: frozenset(),
    S.NO_SHOW: frozenset(),
    S.REJECTED: frozenset(),
    S.EXPIRED: frozenset(),
}

TERMINAL: frozenset[S] = frozenset(s for s, nxt in TRANSITIONS.items() if not nxt)
INITIAL_PATIENT: frozenset[S] = frozenset({S.REQUESTED, S.PENDING_CONFIRMATION})
INITIAL_STAFF: frozenset[S] = frozenset({S.REQUESTED, S.PENDING_CONFIRMATION, S.CONFIRMED})
SYSTEM_ONLY_TARGETS: frozenset[S] = frozenset({S.EXPIRED})  # only the expiry worker may set these
REASON_REQUIRED: frozenset[S] = frozenset({S.CANCELLED, S.REJECTED})
HOLDS_SLOT: frozenset[S] = frozenset(SLOT_BLOCKING_STATUSES)
# moving into one of these from a non-holding state must re-acquire the slot under lock
REACQUIRES_SLOT_ON_ENTRY: frozenset[S] = frozenset({S.PENDING_CONFIRMATION})
# statuses that may only be entered once the appointment start time is reached
NOT_BEFORE_START: frozenset[S] = frozenset({S.NO_SHOW})


class InvalidTransition(ValueError):
    def __init__(self, current: S, target: S):
        self.current, self.target = current, target
        allowed = ", ".join(sorted(s.value for s in TRANSITIONS[current])) or "none (terminal state)"
        super().__init__(f"Cannot move appointment from {current.value} to {target.value}. Allowed: {allowed}.")


def allowed_next(current: S) -> list[S]:
    return sorted(TRANSITIONS[current], key=lambda s: s.value)


def can_transition(current: S, target: S) -> bool:
    return target in TRANSITIONS[current]


def assert_transition(current: S, target: S) -> None:
    if not can_transition(current, target):
        raise InvalidTransition(current, target)


def releases_slot(current: S, target: S) -> bool:
    """True when the move frees a calendar slot (drives cache invalidation + waitlist offers)."""
    return current in HOLDS_SLOT and target not in HOLDS_SLOT
