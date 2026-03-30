"""Data models for patient transfer analysis."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class TransferRecord:
    """患者转科记录."""
    patient_id: str
    from_dept: str
    to_dept: str
    transfer_time: datetime
    reason: str
    accepted: bool
    transfer_id: Optional[str] = None

    def __post_init__(self):
        if self.transfer_id is None:
            self.transfer_id = f"TR_{self.patient_id}_{self.transfer_time.strftime('%Y%m%d%H%M%S')}"


@dataclass
class Consultation:
    """会诊记录."""
    consultation_id: str
    requester_dept: str
    target_dept: str
    request_time: datetime
    accepted: bool
    response_time: Optional[datetime] = None

    @property
    def response_duration_hours(self) -> Optional[float]:
        """计算响应时长（小时）."""
        if self.response_time:
            delta = self.response_time - self.request_time
            return delta.total_seconds() / 3600
        return None


@dataclass
class DepartmentStats:
    """科室统计数据."""
    dept_id: str
    name: str
    admission_count: int = 0
    transfer_out_count: int = 0
    transfer_in_count: int = 0
    avg_los: float = 0.0  # average length of stay (days)
    consultation_sent_count: int = 0
    consultation_received_count: int = 0
    consultation_rejected_count: int = 0

    @property
    def transfer_balance(self) -> int:
        """转入转出平衡指数."""
        return self.transfer_in_count - self.transfer_out_count

    @property
    def rejection_rate(self) -> float:
        """会诊拒绝率."""
        if self.consultation_received_count == 0:
            return 0.0
        return self.consultation_rejected_count / self.consultation_received_count


@dataclass
class TransferGraph:
    """科室流转拓扑图数据."""
    nodes: list = field(default_factory=list)
    edges: list = field(default_factory=list)  # [(from_dept, to_dept, weight), ...]

    def to_dict(self) -> dict:
        return {
            "nodes": self.nodes,
            "edges": self.edges
        }


@dataclass
class BarrierReport:
    """壁垒检测报告."""
    one_way_barriers: list = field(default_factory=list)  # [{"type": "only_out", "dept": "xxx"}, ...]
    transfer_delays: list = field(default_factory=list)  # [{"dept": "xxx", "avg_delay_days": 3.2}, ...]
    referral_loops: list = field(default_factory=list)  # [{"patient_id": "xxx", "loop": ["dept1", "dept2", "dept1"]}, ...]

    def has_barriers(self) -> bool:
        return len(self.one_way_barriers) > 0 or len(self.transfer_delays) > 0 or len(self.referral_loops) > 0


@dataclass
class TerritoryIndex:
    """领地保护指数."""
    dept_id: str
    dept_name: str
    overall_score: float  # 0-1, higher = more territorial
    barrier_score: float  # 0-1
    rejection_score: float  # 0-1
    los_score: float  # 0-1

    def to_dict(self) -> dict:
        return {
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
            "overall_score": round(self.overall_score, 3),
            "barrier_score": round(self.barrier_score, 3),
            "rejection_score": round(self.rejection_score, 3),
            "los_score": round(self.los_score, 3)
        }


@dataclass
class AnalysisResult:
    """完整分析结果."""
    transfer_records: list = field(default_factory=list)
    consultations: list = field(default_factory=list)
    department_stats: dict = field(default_factory=dict)  # dept_id -> DepartmentStats
    transfer_graph: TransferGraph = field(default_factory=TransferGraph)
    barrier_report: BarrierReport = field(default_factory=BarrierReport)
    territory_index: list = field(default_factory=list)  # list of TerritoryIndex, sorted

    def to_dict(self) -> dict:
        return {
            "department_count": len(self.department_stats),
            "transfer_record_count": len(self.transfer_records),
            "consultation_count": len(self.consultations),
            "department_stats": {k: v.__dict__ for k, v in self.department_stats.items()},
            "transfer_graph": self.transfer_graph.to_dict(),
            "barrier_report": {
                "one_way_barriers": self.barrier_report.one_way_barriers,
                "transfer_delays": self.barrier_report.transfer_delays,
                "referral_loops": self.barrier_report.referral_loops
            },
            "territory_index": [t.to_dict() for t in self.territory_index]
        }
