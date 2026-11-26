"""
Pending-call priority queue implementation.
Requirements:
- Multi-tier priority ordering: P1 > P2 > P3 > P4.
- FIFO within priority: earlier call time first.
- Priority aging: after waiting longer than 2x the response target, promote priority by 1 tier.
  Targets: P1: 8m, P2: 15m, P3: 30m, P4: 60m.
  2x Targets: P2: 30m -> P1, P3: 60m -> P2, P4: 120m -> P3. (P1 cannot be promoted).
- Promote a call only once (track promoted_once: bool).
- Pre-empted calls return to the head of their priority tier (retaining original call_ts).
- Deterministic tie-breaking: lower call_id.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional, Dict
from .models import Priority, Call

# Response target thresholds (in minutes)
RESPONSE_TARGETS_MINUTES = {
    Priority.P1: 8,
    Priority.P2: 15,
    Priority.P3: 30,
    Priority.P4: 60,
}


@dataclass
class QueueItem:
    call: Call
    priority: Priority
    promoted_once: bool = False
    is_preempted: bool = False
    reinsert_index: int = 0  # Sequence number for tie-breaking or head insertion

    @property
    def call_id(self) -> str:
        return self.call.call_id

    @property
    def call_ts(self) -> datetime:
        return self.call.call_ts


class PriorityQueue:
    def __init__(self):
        # We maintain items as an ordered list or structured tiers
        self._items: List[QueueItem] = []
        self._seq: int = 0

    def push(self, call: Call, initial_priority: Priority) -> QueueItem:
        """Add a new call to the priority queue."""
        self._seq += 1
        item = QueueItem(
            call=call,
            priority=initial_priority,
            promoted_once=False,
            is_preempted=False,
            reinsert_index=self._seq,
        )
        self._items.append(item)
        return item

    def reinsert_preempted(self, item: QueueItem) -> None:
        """
        Reinsert a pre-empted call at the head of its priority class.
        Mark is_preempted=True so it sorts before normal waiting calls in that priority.
        """
        self._seq += 1
        item.is_preempted = True
        item.reinsert_index = 0  # 0 sorts before normal positive sequence numbers
        if item not in self._items:
            self._items.append(item)

    def remove(self, call_id: str) -> Optional[QueueItem]:
        """Remove a call by ID (e.g. when cancelled or assigned)."""
        for i, item in enumerate(self._items):
            if item.call_id == call_id:
                return self._items.pop(i)
        return None

    def age_queue(self, current_ts: datetime) -> List[str]:
        """
        Applies priority aging rule:
        If call waiting time > 2 * response_target and not promoted_once:
        promote priority by 1 tier (e.g. P4 -> P3, P3 -> P2, P2 -> P1).
        P1 calls cannot be promoted.
        Returns list of promoted call_ids.
        """
        promoted_ids: List[str] = []
        for item in self._items:
            if item.promoted_once or item.priority == Priority.P1:
                continue

            target_m = RESPONSE_TARGETS_MINUTES[item.priority]
            aging_threshold = timedelta(minutes=2 * target_m)
            waiting_time = current_ts - item.call.call_ts

            if waiting_time > aging_threshold:
                # Promote by 1 tier
                if item.priority == Priority.P4:
                    item.priority = Priority.P3
                elif item.priority == Priority.P3:
                    item.priority = Priority.P2
                elif item.priority == Priority.P2:
                    item.priority = Priority.P1

                item.promoted_once = True
                promoted_ids.append(item.call_id)

        return promoted_ids

    def peek(self) -> Optional[QueueItem]:
        """Return the highest priority item without removing it."""
        items = self.get_ordered_items()
        return items[0] if items else None

    def pop(self) -> Optional[QueueItem]:
        """Pop the highest priority item."""
        items = self.get_ordered_items()
        if not items:
            return None
        top_item = items[0]
        self._items.remove(top_item)
        return top_item

    def get_ordered_items(self) -> List[QueueItem]:
        """
        Sort order:
        1. priority (P1 < P2 < P3 < P4 numerically, where 1 is highest priority)
        2. is_preempted (True precedes False: pre-empted calls at the head of their tier)
        3. call_ts (FIFO: earlier call first)
        4. reinsert_index (earlier index first)
        5. call_id (lexicographical tie-breaker)
        """
        return sorted(
            self._items,
            key=lambda x: (
                x.priority.value,
                0 if x.is_preempted else 1,
                x.call.call_ts,
                x.reinsert_index,
                x.call.call_id,
            ),
        )

    def __len__(self) -> int:
        return len(self._items)

    def is_empty(self) -> bool:
        return len(self._items) == 0
