"""
Unit tests for PriorityQueue (aging, tie-breaking, pre-emption reinsertion).
"""
from datetime import datetime, timedelta
from decimal import Decimal
from engine.models import Call, ComplaintCategory, Priority
from engine.queue import PriorityQueue, QueueItem


def make_call(call_id: str, ts: datetime, priority: Priority = Priority.P4) -> Call:
    return Call(
        call_id=call_id,
        call_ts=ts,
        latitude=Decimal("12.971600"),
        longitude=Decimal("77.594600"),
        complaint_category=ComplaintCategory.MINOR_INJURY,
        symptom_flags=set(),
        caller_reported_age=30,
        patients=1,
        bpl=False,
        government_referred=False,
    )


def test_queue_ordering_priorities():
    q = PriorityQueue()
    t0 = datetime(2026, 10, 7, 10, 0, 0)
    c_p4 = make_call("CALL-0004", t0)
    c_p2 = make_call("CALL-0002", t0)
    c_p1 = make_call("CALL-0001", t0)
    c_p3 = make_call("CALL-0003", t0)

    q.push(c_p4, Priority.P4)
    q.push(c_p2, Priority.P2)
    q.push(c_p1, Priority.P1)
    q.push(c_p3, Priority.P3)

    popped = [q.pop().call_id for _ in range(4)]
    assert popped == ["CALL-0001", "CALL-0002", "CALL-0003", "CALL-0004"]


def test_queue_fifo_within_same_priority():
    q = PriorityQueue()
    t0 = datetime(2026, 10, 7, 10, 0, 0)
    t1 = t0 + timedelta(minutes=5)
    t2 = t0 + timedelta(minutes=10)

    c1 = make_call("CALL-0001", t1)
    c2 = make_call("CALL-0002", t0)  # Earlier!
    c3 = make_call("CALL-0003", t2)

    q.push(c1, Priority.P3)
    q.push(c2, Priority.P3)
    q.push(c3, Priority.P3)

    assert q.pop().call_id == "CALL-0002"
    assert q.pop().call_id == "CALL-0001"
    assert q.pop().call_id == "CALL-0003"


def test_queue_priority_aging():
    q = PriorityQueue()
    # P3 target is 30m; 2x target is 60m.
    t_call = datetime(2026, 10, 7, 10, 0, 0)
    c = make_call("CALL-0001", t_call)
    q.push(c, Priority.P3)

    # After 59 minutes: not yet aged
    t_check1 = t_call + timedelta(minutes=59)
    promoted = q.age_queue(t_check1)
    assert len(promoted) == 0
    assert q.peek().priority == Priority.P3

    # After 61 minutes: aged P3 -> P2
    t_check2 = t_call + timedelta(minutes=61)
    promoted = q.age_queue(t_check2)
    assert promoted == ["CALL-0001"]
    assert q.peek().priority == Priority.P2

    # After 120 minutes: cannot be promoted again (promoted_once is True)
    t_check3 = t_call + timedelta(minutes=125)
    promoted2 = q.age_queue(t_check3)
    assert len(promoted2) == 0
    assert q.peek().priority == Priority.P2


def test_queue_preempted_call_head_insertion():
    q = PriorityQueue()
    t0 = datetime(2026, 10, 7, 10, 0, 0)
    t1 = t0 + timedelta(minutes=2)

    c_regular = make_call("CALL-0001", t0)
    c_preempted = make_call("CALL-0002", t1)  # Later call_ts

    q.push(c_regular, Priority.P3)
    item_preempt = QueueItem(call=c_preempted, priority=Priority.P3)
    q.reinsert_preempted(item_preempt)

    # Pre-empted item must be at the head of P3 despite later call_ts
    assert q.peek().call_id == "CALL-0002"
    assert q.pop().call_id == "CALL-0002"
    assert q.pop().call_id == "CALL-0001"
