"""
Test queue aging promotion for P2->P1 after double target time (BR-06).
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal

from engine.models import Call, ComplaintCategory, Priority
from engine.queue import PriorityQueue, QueueItem


def make_call(call_id: str, ts: datetime, priority: Priority = Priority.P2) -> Call:
    return Call(
        call_id=call_id,
        call_ts=ts,
        latitude=Decimal("12.971600"),
        longitude=Decimal("77.594600"),
        complaint_category=ComplaintCategory.CHEST_PAIN,
        symptom_flags=set(),
        caller_reported_age=40,
        patients=1,
        bpl=False,
        government_referred=False,
    )


def test_p2_aging_to_p1_after_double_target():
    q = PriorityQueue()
    t0 = datetime(2026, 10, 7, 8, 0, 0)
    call = make_call("CALL-P2", t0, priority=Priority.P2)
    q.push(call, Priority.P2)

    # P2 target is 15 min; double is 30 min.
    t_check = t0 + timedelta(minutes=31)
    promoted = q.age_queue(t_check)
    # Should promote the call to P1
    assert promoted == ["CALL-P2"]
    assert q.peek().priority == Priority.P1
