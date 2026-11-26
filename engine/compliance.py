"""
Response-time compliance and KPI aggregation (BR-23, BR-24).
Requirements:
- Response Time = ON_SCENE ts - call_ts.
- Thresholds:
    * P1: <= 8 minutes (480 seconds)
    * P2: <= 15 minutes (900 seconds)
    * P3: <= 30 minutes (1800 seconds)
    * P4: <= 60 minutes (3600 seconds)
- Pre-empted calls: use the original call_ts (arrival time), not pre-emption time.
- Multi-unit incidents: response time is measured to the arrival of the FIRST unit on scene.
- Grouping: by date of call_ts and priority (P1, P2, P3, P4).
- Metrics calculated:
    * date: YYYY-MM-DD
    * priority: P1, P2, P3, P4
    * calls: total calls for that priority on that date
    * compliant: count of calls with response_time <= threshold
    * compliance_pct: (compliant / calls) * 100, formatted as plain number (e.g. 85.00 or 100.0)
    * median_response_minutes: standard median of response times in minutes (rounded to 2 decimal places)
- Output format: one row per priority per PRINT_COMPLIANCE command.
"""
import statistics
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
from .models import Priority

TARGET_THRESHOLDS_SECONDS = {
    Priority.P1: 8 * 60,
    Priority.P2: 15 * 60,
    Priority.P3: 30 * 60,
    Priority.P4: 60 * 60,
}


@dataclass
class CallResponseRecord:
    call_id: str
    call_ts: datetime
    priority: Priority
    first_on_scene_ts: Optional[datetime] = None

    @property
    def response_time_seconds(self) -> Optional[float]:
        if self.first_on_scene_ts:
            return (self.first_on_scene_ts - self.call_ts).total_seconds()
        return None

    @property
    def response_time_minutes(self) -> Optional[float]:
        sec = self.response_time_seconds
        return round(sec / 60.0, 2) if sec is not None else None

    @property
    def is_compliant(self) -> Optional[bool]:
        sec = self.response_time_seconds
        if sec is None:
            return None
        target = TARGET_THRESHOLDS_SECONDS[self.priority]
        return sec <= target


@dataclass(frozen=True)
class ComplianceReportRow:
    date: str
    priority: str
    calls: int
    compliant: int
    compliance_pct: float
    median_response_minutes: float


class ComplianceTracker:
    def __init__(self):
        # call_id -> CallResponseRecord
        self.records: Dict[str, CallResponseRecord] = {}

    def register_call(self, call_id: str, call_ts: datetime, priority: Priority) -> None:
        if call_id not in self.records:
            self.records[call_id] = CallResponseRecord(
                call_id=call_id,
                call_ts=call_ts,
                priority=priority,
                first_on_scene_ts=None,
            )

    def record_on_scene(self, call_id: str, on_scene_ts: datetime) -> None:
        rec = self.records.get(call_id)
        if rec:
            # Measure to the FIRST unit arrival on scene
            if rec.first_on_scene_ts is None or on_scene_ts < rec.first_on_scene_ts:
                rec.first_on_scene_ts = on_scene_ts

    def generate_compliance_for_date(self, target_date_str: str) -> List[ComplianceReportRow]:
        """
        Generates compliance rows for all 4 priorities (P1, P2, P3, P4) for the given date (YYYY-MM-DD).
        """
        rows: List[ComplianceReportRow] = []

        # Filter calls that arrived on target_date
        date_calls = [
            r for r in self.records.values()
            if r.call_ts.strftime("%Y-%m-%d") == target_date_str
        ]

        for prio in (Priority.P1, Priority.P2, Priority.P3, Priority.P4):
            prio_calls = [r for r in date_calls if r.priority == prio]
            total_count = len(prio_calls)

            # Calls that reached scene
            completed = [r for r in prio_calls if r.first_on_scene_ts is not None]
            compliant_count = sum(1 for r in completed if r.is_compliant)

            if total_count > 0:
                pct = round((compliant_count / total_count) * 100.0, 2)
            else:
                pct = 0.0

            if completed:
                times_min = [r.response_time_minutes for r in completed if r.response_time_minutes is not None]
                med_val = round(float(statistics.median(times_min)), 2)
            else:
                med_val = 0.0

            rows.append(
                ComplianceReportRow(
                    date=target_date_str,
                    priority=f"P{prio.value}",
                    calls=total_count,
                    compliant=compliant_count,
                    compliance_pct=pct,
                    median_response_minutes=med_val,
                )
            )

        return rows
