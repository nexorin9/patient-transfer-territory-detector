"""会诊拒绝率异常检测模块.

检测各科室会诊邀请拒绝率，识别异常高的拒绝模式。
"""

from dataclasses import dataclass, field
from typing import Optional
import statistics

from .models import Consultation


@dataclass
class DepartmentRejectionStats:
    """科室会诊拒绝统计数据."""
    dept_id: str
    dept_name: str
    consultation_sent: int = 0       # 发起会诊数
    consultation_received: int = 0  # 接收会诊数（作为目标科室）
    consultation_accepted: int = 0  # 接受的会诊数
    consultation_rejected: int = 0  # 拒绝的会诊数
    rejection_rate: float = 0.0     # 拒绝率 (0-1)
    avg_response_hours: float = 0.0  # 平均响应时长（小时）

    # 异常检测标记
    is_outlier: bool = False
    outlier_type: Optional[str] = None  # "high_rejection", "no_response", "slow_response"
    z_score: float = 0.0  # Z-score（用于异常检测）

    def to_dict(self) -> dict:
        return {
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
            "consultation_sent": self.consultation_sent,
            "consultation_received": self.consultation_received,
            "consultation_accepted": self.consultation_accepted,
            "consultation_rejected": self.consultation_rejected,
            "rejection_rate": round(self.rejection_rate, 4),
            "avg_response_hours": round(self.avg_response_hours, 2) if self.avg_response_hours > 0 else None,
            "is_outlier": self.is_outlier,
            "outlier_type": self.outlier_type,
            "z_score": round(self.z_score, 3)
        }


@dataclass
class RejectionTimeDistribution:
    """拒绝响应时间分布."""
    total_rejected: int = 0
    avg_rejection_hours: float = 0.0
    median_rejection_hours: float = 0.0
    min_rejection_hours: float = 0.0
    max_rejection_hours: float = 0.0
    std_dev: float = 0.0

    # 分位数
    p25_hours: float = 0.0
    p75_hours: float = 0.0
    p90_hours: float = 0.0

    # 快速拒绝（<24h）和延迟拒绝（>72h）统计
    quick_rejections: int = 0  # <24小时
    slow_rejections: int = 0   # >72小时

    def to_dict(self) -> dict:
        return {
            "total_rejected": self.total_rejected,
            "avg_rejection_hours": round(self.avg_rejection_hours, 2),
            "median_rejection_hours": round(self.median_rejection_hours, 2),
            "min_rejection_hours": round(self.min_rejection_hours, 2),
            "max_rejection_hours": round(self.max_rejection_hours, 2),
            "std_dev": round(self.std_dev, 2),
            "p25_hours": round(self.p25_hours, 2),
            "p75_hours": round(self.p75_hours, 2),
            "p90_hours": round(self.p90_hours, 2),
            "quick_rejections": self.quick_rejections,
            "slow_rejections": self.slow_rejections
        }


@dataclass
class ConsultationAnalysisResult:
    """会诊分析结果."""
    department_stats: dict[str, DepartmentRejectionStats] = field(default_factory=dict)
    rejection_distribution: Optional[RejectionTimeDistribution] = None
    outlier_departments: list[str] = field(default_factory=list)  # 异常科室ID列表
    overall_rejection_rate: float = 0.0
    total_consultations: int = 0
    total_rejected: int = 0

    def to_dict(self) -> dict:
        return {
            "department_stats": {k: v.to_dict() for k, v in self.department_stats.items()},
            "rejection_distribution": self.rejection_distribution.to_dict() if self.rejection_distribution else None,
            "outlier_departments": self.outlier_departments,
            "overall_rejection_rate": round(self.overall_rejection_rate, 4),
            "total_consultations": self.total_consultations,
            "total_rejected": self.total_rejected
        }


def calculate_consultation_rejection_rate(
    consultations: list[Consultation],
    dept_names: dict[str, str]
) -> dict[str, DepartmentRejectionStats]:
    """计算每个科室的会诊拒绝率.

    Args:
        consultations: 会诊记录列表
        dept_names: 科室ID到名称的映射

    Returns:
        dept_id -> DepartmentRejectionStats 字典
    """
    stats: dict[str, DepartmentRejectionStats] = {}

    # 初始化所有科室
    for dept_id, dept_name in dept_names.items():
        stats[dept_id] = DepartmentRejectionStats(
            dept_id=dept_id,
            dept_name=dept_name
        )

    # 统计会诊数据
    for cons in consultations:
        # 作为发起科室（requester）
        if cons.requester_dept in stats:
            stats[cons.requester_dept].consultation_sent += 1

        # 作为目标科室（target）
        if cons.target_dept in stats:
            stats[cons.target_dept].consultation_received += 1
            if cons.accepted:
                stats[cons.target_dept].consultation_accepted += 1
            else:
                stats[cons.target_dept].consultation_rejected += 1

    # 计算拒绝率和平均响应时长
    for dept_id, dept_stats in stats.items():
        # 计算拒绝率
        if dept_stats.consultation_received > 0:
            dept_stats.rejection_rate = dept_stats.consultation_rejected / dept_stats.consultation_received
        else:
            dept_stats.rejection_rate = 0.0

        # 计算平均响应时长（只统计接受的会诊）
        accepted_with_response = [
            c.response_duration_hours
            for c in consultations
            if c.target_dept == dept_id and c.accepted and c.response_duration_hours is not None
        ]
        if accepted_with_response:
            dept_stats.avg_response_hours = statistics.mean(accepted_with_response)

    return stats


def detect_rejection_outliers(
    dept_stats: dict[str, DepartmentRejectionStats],
    method: str = "zscore",
    threshold: float = 2.0,
    min_samples: int = 5
) -> dict[str, DepartmentRejectionStats]:
    """用统计方法检测异常高拒绝率科室.

    Args:
        dept_stats: 科室统计数据
        method: 检测方法，"zscore" 或 "iqr"
        threshold: 阈值（Z-score > threshold 或 IQR倍数）
        min_samples: 最小样本数（少于该值不进行统计异常检测）

    Returns:
        更新后的 dept_stats（含异常标记）
    """
    # 只考虑有数据的科室
    valid_stats = {k: v for k, v in dept_stats.items() if v.consultation_received >= min_samples}

    if len(valid_stats) < 3:
        # 数据太少，无法做统计异常检测
        for dept_id in dept_stats:
            if dept_stats[dept_id].consultation_received > 0:
                dept_stats[dept_id].is_outlier = False
                dept_stats[dept_id].outlier_type = None
        return dept_stats

    rejection_rates = [v.rejection_rate for v in valid_stats.values()]

    if method == "zscore":
        # Z-score 方法
        mean_rate = statistics.mean(rejection_rates)
        if statistics.stdev(rejection_rates) > 0:
            stdev_rate = statistics.stdev(rejection_rates)
        else:
            stdev_rate = 0.0

        for dept_id, stats in valid_stats.items():
            if stdev_rate > 0:
                stats.z_score = (stats.rejection_rate - mean_rate) / stdev_rate
            else:
                stats.z_score = 0.0

            # 异常高拒绝率：Z-score > threshold 且拒绝率高于均值
            if stats.z_score > threshold and stats.rejection_rate > mean_rate:
                stats.is_outlier = True
                stats.outlier_type = "high_rejection"
            # 无响应科室：有收到会诊但全部拒绝
            elif stats.consultation_received > 0 and stats.consultation_accepted == 0:
                stats.is_outlier = True
                stats.outlier_type = "no_response"

    elif method == "iqr":
        # IQR（四分位距）方法
        sorted_rates = sorted(rejection_rates)
        n = len(sorted_rates)

        # 计算四分位数
        q1_idx = n // 4
        q3_idx = 3 * n // 4
        q1 = sorted_rates[q1_idx]
        q3 = sorted_rates[q3_idx]
        iqr = q3 - q1

        upper_bound = q3 + threshold * iqr

        for dept_id, stats in valid_stats.items():
            if stats.rejection_rate > upper_bound and stats.consultation_received > 0:
                stats.is_outlier = True
                stats.outlier_type = "high_rejection"

    # 标记慢响应异常（响应时间过长）
    for dept_id, stats in valid_stats.items():
        if not stats.is_outlier and stats.avg_response_hours > 72:  # >72小时响应
            stats.is_outlier = True
            stats.outlier_type = "slow_response"

    return dept_stats


def get_rejection_time_distribution(
    consultations: list[Consultation]
) -> RejectionTimeDistribution:
    """分析拒绝响应时间分布.

    Args:
        consultations: 会诊记录列表

    Returns:
        RejectionTimeDistribution 对象
    """
    # 收集所有拒绝会诊的响应时长
    rejected_with_time = [
        c.response_duration_hours
        for c in consultations
        if not c.accepted and c.response_duration_hours is not None
    ]

    if not rejected_with_time:
        return RejectionTimeDistribution()

    rejected_with_time.sort()

    n = len(rejected_with_time)

    dist = RejectionTimeDistribution()
    dist.total_rejected = n
    dist.avg_rejection_hours = statistics.mean(rejected_with_time)
    dist.median_rejection_hours = statistics.median(rejected_with_time)
    dist.min_rejection_hours = min(rejected_with_time)
    dist.max_rejection_hours = max(rejected_with_time)

    if n > 1:
        dist.std_dev = statistics.stdev(rejected_with_time)

    # 计算分位数
    p25_idx = n // 4
    p75_idx = 3 * n // 4
    p90_idx = int(n * 0.9)

    dist.p25_hours = rejected_with_time[p25_idx]
    dist.p75_hours = rejected_with_time[p75_idx]
    dist.p90_hours = rejected_with_time[p90_idx]

    # 统计快速拒绝和延迟拒绝
    dist.quick_rejections = sum(1 for h in rejected_with_time if h < 24)
    dist.slow_rejections = sum(1 for h in rejected_with_time if h > 72)

    return dist


def analyze_consultations(
    consultations: list[Consultation],
    dept_names: dict[str, str],
    outlier_method: str = "zscore",
    outlier_threshold: float = 2.0,
    min_samples: int = 5
) -> ConsultationAnalysisResult:
    """综合会诊分析.

    Args:
        consultations: 会诊记录列表
        dept_names: 科室ID到名称的映射
        outlier_method: 异常检测方法
        outlier_threshold: 异常检测阈值
        min_samples: 最小样本数（少于该值不进行统计异常检测）

    Returns:
        ConsultationAnalysisResult 对象
    """
    # 计算各科室拒绝率
    dept_stats = calculate_consultation_rejection_rate(consultations, dept_names)

    # 检测异常科室
    dept_stats = detect_rejection_outliers(
        dept_stats,
        method=outlier_method,
        threshold=outlier_threshold,
        min_samples=min_samples
    )

    # 计算拒绝响应时间分布
    rejection_dist = get_rejection_time_distribution(consultations)

    # 汇总统计
    outlier_depts = [dept_id for dept_id, stats in dept_stats.items() if stats.is_outlier]
    total_consultations = len(consultations)
    total_rejected = sum(1 for c in consultations if not c.accepted)

    result = ConsultationAnalysisResult(
        department_stats=dept_stats,
        rejection_distribution=rejection_dist,
        outlier_departments=outlier_depts,
        overall_rejection_rate=total_rejected / total_consultations if total_consultations > 0 else 0.0,
        total_consultations=total_consultations,
        total_rejected=total_rejected
    )

    return result


def format_analysis_report(result: ConsultationAnalysisResult) -> str:
    """格式化会诊分析报告（供CLI输出）.

    Args:
        result: 会诊分析结果

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("\n" + "=" * 60)
    lines.append("会诊拒绝率分析报告")
    lines.append("=" * 60)

    lines.append(f"\n总体统计:")
    lines.append(f"  会诊总数: {result.total_consultations}")
    lines.append(f"  拒绝总数: {result.total_rejected}")
    lines.append(f"  整体拒绝率: {result.overall_rejection_rate * 100:.1f}%")

    # 拒绝响应时间分布
    if result.rejection_distribution:
        dist = result.rejection_distribution
        lines.append(f"\n拒绝响应时间分布:")
        lines.append(f"  平均响应时长: {dist.avg_rejection_hours:.1f} 小时")
        lines.append(f"  中位响应时长: {dist.median_rejection_hours:.1f} 小时")
        lines.append(f"  最短响应时长: {dist.min_rejection_hours:.1f} 小时")
        lines.append(f"  最长响应时长: {dist.max_rejection_hours:.1f} 小时")
        lines.append(f"  快速拒绝(<24h): {dist.quick_rejections} 次")
        lines.append(f"  延迟拒绝(>72h): {dist.slow_rejections} 次")

    # 异常科室
    if result.outlier_departments:
        lines.append(f"\n异常科室 (拒绝率异常高):")
        for dept_id in result.outlier_departments:
            stats = result.department_stats.get(dept_id)
            if stats:
                lines.append(
                    f"  {stats.dept_name}({dept_id}): "
                    f"拒绝率 {stats.rejection_rate * 100:.1f}%, "
                    f"类型: {stats.outlier_type or 'unknown'}"
                )

    # 各科室详细统计
    lines.append(f"\n各科室会诊统计:")
    lines.append(f"{'科室':<12} {'发起':<6} {'接收':<6} {'接受':<6} {'拒绝':<6} {'拒绝率':<8} {'异常'}")
    lines.append("-" * 60)

    # 按拒绝率排序
    sorted_stats = sorted(
        result.department_stats.values(),
        key=lambda x: x.rejection_rate,
        reverse=True
    )

    for stats in sorted_stats:
        outlier_mark = "*" if stats.is_outlier else ""
        lines.append(
            f"{stats.dept_name:<12} "
            f"{stats.consultation_sent:<6} "
            f"{stats.consultation_received:<6} "
            f"{stats.consultation_accepted:<6} "
            f"{stats.consultation_rejected:<6} "
            f"{stats.rejection_rate * 100:>6.1f}% "
            f"{outlier_mark}"
        )

    lines.append("=" * 60)

    return "\n".join(lines)


if __name__ == "__main__":
    # 测试代码
    from .sample_data_generator import generate_consultations, DEPARTMENTS

    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}
    consultations = generate_consultations(200)

    result = analyze_consultations(consultations, dept_names)

    print(format_analysis_report(result))

    # 输出JSON格式
    import json
    print("\n\nJSON输出:")
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))