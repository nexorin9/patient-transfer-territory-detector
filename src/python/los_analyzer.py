"""患者留院时间异常分析模块.

分析各科室患者平均住院日，检测留院时间异常（过长或过短），
结合壁垒检测结果，关联留院时间与流转障碍。
"""

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from .models import TransferRecord, DepartmentStats


@dataclass
class LOSOutlier:
    """留院时间异常科室."""
    dept_id: str
    dept_name: str
    avg_los: float
    outlier_type: str  # "too_long", "too_short"
    z_score: float = 0.0
    deviation_days: float = 0.0  # 与均值的偏差（天）

    def to_dict(self) -> dict:
        return {
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
            "avg_los": round(self.avg_los, 2),
            "outlier_type": self.outlier_type,
            "z_score": round(self.z_score, 3),
            "deviation_days": round(self.deviation_days, 2)
        }


@dataclass
class LOSDistribution:
    """留院时间分布统计."""
    mean: float = 0.0
    median: float = 0.0
    std_dev: float = 0.0
    min_value: float = 0.0
    max_value: float = 0.0
    q1: float = 0.0  # 25分位
    q3: float = 0.0  # 75分位
    iqr: float = 0.0  # 四分位距
    total_depts: int = 0

    def to_dict(self) -> dict:
        return {
            "mean": round(self.mean, 2),
            "median": round(self.median, 2),
            "std_dev": round(self.std_dev, 2),
            "min": round(self.min_value, 2),
            "max": round(self.max_value, 2),
            "q1": round(self.q1, 2),
            "q3": round(self.q3, 2),
            "iqr": round(self.iqr, 2),
            "total_depts": self.total_depts
        }


@dataclass
class LOSBarrierCorrelation:
    """留院时间与流转障碍关联分析."""
    dept_id: str
    dept_name: str
    avg_los: float
    has_barrier: bool
    barrier_type: Optional[str] = None
    barrier_score: float = 0.0
    los_outlier: bool = False
    los_outlier_type: Optional[str] = None
    correlation_flag: str = "normal"  # "normal", "concern", "critical"

    def to_dict(self) -> dict:
        return {
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
            "avg_los": round(self.avg_los, 2),
            "has_barrier": self.has_barrier,
            "barrier_type": self.barrier_type,
            "barrier_score": round(self.barrier_score, 3) if self.barrier_score else 0.0,
            "los_outlier": self.los_outlier,
            "los_outlier_type": self.los_outlier_type,
            "correlation_flag": self.correlation_flag
        }


@dataclass
class LOSAnalysisResult:
    """留院时间分析结果."""
    department_los: dict = None  # dept_id -> avg_los
    distribution: LOSDistribution = None
    outliers: list = None
    barrier_correlations: list = None

    def __post_init__(self):
        if self.department_los is None:
            self.department_los = {}
        if self.distribution is None:
            self.distribution = LOSDistribution()
        if self.outliers is None:
            self.outliers = []
        if self.barrier_correlations is None:
            self.barrier_correlations = []

    def to_dict(self) -> dict:
        return {
            "department_los": {k: round(v, 2) for k, v in self.department_los.items()},
            "distribution": self.distribution.to_dict(),
            "outliers": [o.to_dict() for o in self.outliers],
            "barrier_correlations": [c.to_dict() for c in self.barrier_correlations]
        }


def calculate_department_avg_los(
    dept_stats: dict[str, DepartmentStats]
) -> dict[str, float]:
    """计算各科室平均住院日.

    Args:
        dept_stats: 科室统计数据字典 (dept_id -> DepartmentStats)

    Returns:
        dept_id -> avg_los 字典
    """
    return {
        dept_id: stats.avg_los
        for dept_id, stats in dept_stats.items()
    }


def detect_los_outliers(
    dept_stats: dict[str, DepartmentStats],
    dept_names: dict[str, str],
    method: str = "iqr",  # "iqr" or "zscore"
    iqr_multiplier: float = 1.5,
    zscore_threshold: float = 2.0
) -> list[LOSOutlier]:
    """检测留院时间异常（与其他同级医院标杆对比或科室历史对比）.

    Args:
        dept_stats: 科室统计数据字典
        dept_names: 科室ID到名称的映射
        method: 检测方法，"iqr"（四分位距法）或"zscore"（Z分数法）
        iqr_multiplier: IQR倍数阈值（默认1.5，宽松；2.0，较严格）
        zscore_threshold: Z分数阈值（默认2.0）

    Returns:
        LOSOutlier 列表，按异常程度排序
    """
    los_values = [stats.avg_los for stats in dept_stats.values()]

    if len(los_values) < 3:
        return []

    # 计算统计量
    mean_los = sum(los_values) / len(los_values)
    sorted_values = sorted(los_values)
    median_los = sorted_values[len(sorted_values) // 2]

    # 计算标准差
    variance = sum((x - mean_los) ** 2 for x in los_values) / len(los_values)
    std_dev = math.sqrt(variance)

    # 计算四分位数
    n = len(sorted_values)
    q1_idx = n // 4
    q3_idx = 3 * n // 4
    q1 = sorted_values[q1_idx]
    q3 = sorted_values[q3_idx]
    iqr = q3 - q1

    # 定义正常范围
    if method == "iqr":
        lower_bound = q1 - iqr_multiplier * iqr
        upper_bound = q3 + iqr_multiplier * iqr
    else:  # zscore
        lower_bound = mean_los - zscore_threshold * std_dev
        upper_bound = mean_los + zscore_threshold * std_dev

    # 检测异常
    outliers = []

    for dept_id, stats in dept_stats.items():
        avg_los = stats.avg_los

        if avg_los > upper_bound:
            z_score = (avg_los - mean_los) / std_dev if std_dev > 0 else 0
            outliers.append(LOSOutlier(
                dept_id=dept_id,
                dept_name=dept_names.get(dept_id, dept_id),
                avg_los=avg_los,
                outlier_type="too_long",
                z_score=z_score,
                deviation_days=avg_los - mean_los
            ))
        elif avg_los < lower_bound and std_dev > 0:
            z_score = (avg_los - mean_los) / std_dev
            outliers.append(LOSOutlier(
                dept_id=dept_id,
                dept_name=dept_names.get(dept_id, dept_id),
                avg_los=avg_los,
                outlier_type="too_short",
                z_score=z_score,
                deviation_days=avg_los - mean_los
            ))

    # 按偏差程度排序（先是过长，后是过短）
    outliers.sort(key=lambda x: (-x.deviation_days if x.outlier_type == "too_long" else x.deviation_days))

    return outliers


def get_los_distribution(
    dept_stats: dict[str, DepartmentStats]
) -> LOSDistribution:
    """分析住院日分布（是否有长尾异常）.

    Args:
        dept_stats: 科室统计数据字典

    Returns:
        LOSDistribution 分布统计对象
    """
    los_values = [stats.avg_los for stats in dept_stats.values()]

    if not los_values:
        return LOSDistribution()

    sorted_values = sorted(los_values)
    n = len(sorted_values)
    mean_los = sum(los_values) / n
    median_los = sorted_values[n // 2]

    # 标准差
    variance = sum((x - mean_los) ** 2 for x in los_values) / n
    std_dev = math.sqrt(variance)

    # 四分位数
    q1_idx = n // 4
    q3_idx = 3 * n // 4
    q1 = sorted_values[q1_idx]
    q3 = sorted_values[q3_idx]

    # 检测长尾（极端值比例）
    iqr = q3 - q1
    upper_whisker = q3 + 1.5 * iqr
    lower_whisker = q1 - 1.5 * iqr

    tail_count = sum(1 for v in los_values if v > upper_whisker or v < lower_whisker)

    return LOSDistribution(
        mean=mean_los,
        median=median_los,
        std_dev=std_dev,
        min_value=min(los_values),
        max_value=max(los_values),
        q1=q1,
        q3=q3,
        iqr=iqr,
        total_depts=n
    )


def correlate_los_with_barriers(
    dept_stats: dict[str, DepartmentStats],
    dept_names: dict[str, str],
    barrier_report: dict,
    los_outliers: list[LOSOutlier]
) -> list[LOSBarrierCorrelation]:
    """结合壁垒检测结果，关联留院时间与流转障碍.

    分析哪些科室同时存在留院时间异常和流转壁垒，
    这些组合通常是"领地保护"的重点嫌疑对象。

    Args:
        dept_stats: 科室统计数据字典
        dept_names: 科室ID到名称的映射
        barrier_report: 壁垒检测报告（来自 barrier_detector.py）
        los_outliers: 留院时间异常列表

    Returns:
        LOSBarrierCorrelation 列表
    """
    # 构建壁垒科室字典
    barrier_depts = {}
    for barrier in barrier_report.get("one_way_barriers", []):
        barrier_depts[barrier["dept_id"]] = {
            "type": barrier["barrier_type"],
            "severity": _barrier_type_severity(barrier["barrier_type"])
        }

    # 构建LOS异常字典
    los_outlier_dict = {}
    for outlier in los_outliers:
        los_outlier_dict[outlier.dept_id] = {
            "type": outlier.outlier_type,
            "severity": abs(outlier.deviation_days)
        }

    # 生成关联分析
    correlations = []

    for dept_id, stats in dept_stats.items():
        has_barrier = dept_id in barrier_depts
        barrier_info = barrier_depts.get(dept_id, {})
        has_los_outlier = dept_id in los_outlier_dict

        # 计算关联标志
        correlation_flag = "normal"
        if has_barrier and has_los_outlier:
            # 既有壁垒又有LOS异常，关联性强
            barrier_sev = barrier_info.get("severity", 0)
            los_sev = los_outlier_dict[dept_id].get("severity", 0)
            if barrier_sev >= 2 and los_sev > 2:
                correlation_flag = "critical"
            else:
                correlation_flag = "concern"
        elif has_los_outlier:
            los_outlier_info = los_outlier_dict[dept_id]
            if los_outlier_info["type"] == "too_long":
                # 留院时间过长但无壁垒记录，可能是隐性壁垒
                correlation_flag = "concern"

        correlations.append(LOSBarrierCorrelation(
            dept_id=dept_id,
            dept_name=dept_names.get(dept_id, dept_id),
            avg_los=stats.avg_los,
            has_barrier=has_barrier,
            barrier_type=barrier_info.get("type"),
            barrier_score=barrier_info.get("severity", 0.0),
            los_outlier=has_los_outlier,
            los_outlier_type=los_outlier_dict[dept_id]["type"] if has_los_outlier else None,
            correlation_flag=correlation_flag
        ))

    # 按关联严重程度排序
    flag_order = {"critical": 0, "concern": 1, "normal": 2}
    correlations.sort(key=lambda x: (
        flag_order.get(x.correlation_flag, 2),
        -x.barrier_score if x.has_barrier else 0
    ))

    return correlations


def _barrier_type_severity(barrier_type: str) -> float:
    """根据壁垒类型计算严重程度分数.

    Args:
        barrier_type: 壁垒类型

    Returns:
        严重程度分数（0-3）
    """
    severity_map = {
        "only_out": 3.0,  # 完全只出不进，最严重
        "only_in": 2.5,   # 完全只进不出
        "dominant_out": 2.0,  # 转出远大于转入
        "dominant_in": 1.5,   # 转入远大于转出
    }
    return severity_map.get(barrier_type, 1.0)


def analyze_los(
    dept_stats: dict[str, DepartmentStats],
    dept_names: dict[str, str],
    barrier_report: Optional[dict] = None,
    outlier_method: str = "iqr",
    iqr_multiplier: float = 1.5,
    zscore_threshold: float = 2.0
) -> LOSAnalysisResult:
    """综合留院时间分析.

    Args:
        dept_stats: 科室统计数据字典
        dept_names: 科室ID到名称的映射
        barrier_report: 壁垒检测报告（可选）
        outlier_method: 异常检测方法，"iqr"或"zscore"
        iqr_multiplier: IQR倍数阈值（默认1.5，宽松；2.0，较严格）
        zscore_threshold: Z分数阈值（默认2.0）

    Returns:
        LOSAnalysisResult 综合分析结果
    """
    # 计算各科室平均住院日
    department_los = calculate_department_avg_los(dept_stats)

    # 分析分布
    distribution = get_los_distribution(dept_stats)

    # 检测异常
    outliers = detect_los_outliers(
        dept_stats, dept_names,
        method=outlier_method,
        iqr_multiplier=iqr_multiplier,
        zscore_threshold=zscore_threshold
    )

    # 关联壁垒分析
    barrier_correlations = []
    if barrier_report:
        barrier_correlations = correlate_los_with_barriers(
            dept_stats, dept_names, barrier_report, outliers
        )

    return LOSAnalysisResult(
        department_los=department_los,
        distribution=distribution,
        outliers=outliers,
        barrier_correlations=barrier_correlations
    )


def format_los_report(result: LOSAnalysisResult) -> str:
    """格式化留院时间分析报告（供CLI输出）.

    Args:
        result: 留院时间分析结果

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("\n" + "=" * 60)
    lines.append("患者留院时间（LOS）分析报告")
    lines.append("=" * 60)

    # 分布统计
    dist = result.distribution
    lines.append(f"\n【分布统计】共 {dist.total_depts} 个科室")
    lines.append(f"  平均住院日: {dist.mean:.2f} 天")
    lines.append(f"  中位数: {dist.median:.2f} 天")
    lines.append(f"  标准差: {dist.std_dev:.2f} 天")
    lines.append(f"  范围: {dist.min_value:.2f} ~ {dist.max_value:.2f} 天")
    lines.append(f"  四分位距(IQR): {dist.q1:.2f} ~ {dist.q3:.2f} 天")

    # 异常科室
    if result.outliers:
        lines.append(f"\n【留院时间异常】共检测到 {len(result.outliers)} 个异常科室:")
        lines.append(f"{'科室':<12} {'平均LOS':<10} {'类型':<12} {'Z分数':<8} {'偏差(天)'}")
        lines.append("-" * 60)

        for outlier in result.outliers:
            type_name = "过长" if outlier.outlier_type == "too_long" else "过短"
            lines.append(
                f"{outlier.dept_name:<12} "
                f"{outlier.avg_los:<10.1f} "
                f"{type_name:<12} "
                f"{outlier.z_score:<8.2f} "
                f"{outlier.deviation_days:+.2f}"
            )
    else:
        lines.append("\n【留院时间异常】未检测到显著异常")

    # 壁垒关联分析
    if result.barrier_correlations:
        concern_depts = [c for c in result.barrier_correlations if c.correlation_flag in ("concern", "critical")]
        if concern_depts:
            lines.append(f"\n【留院时间与流转障碍关联】{len(concern_depts)} 个科室存在关联:")
            lines.append(f"{'科室':<12} {'LOS':<8} {'壁垒类型':<12} {'LOS异常':<8} {'关联等级'}")
            lines.append("-" * 60)

            for corr in concern_depts:
                barrier_type = corr.barrier_type or "-"
                los_type = corr.los_outlier_type or "-"
                if corr.los_outlier_type == "too_long":
                    los_type = "过长"
                elif corr.los_outlier_type == "too_short":
                    los_type = "过短"

                flag_name = "⚠️关注" if corr.correlation_flag == "concern" else "🔴严重"
                lines.append(
                    f"{corr.dept_name:<12} "
                    f"{corr.avg_los:<8.1f} "
                    f"{barrier_type:<12} "
                    f"{los_type:<8} "
                    f"{flag_name}"
                )

    lines.append("=" * 60)

    return "\n".join(lines)


if __name__ == "__main__":
    # 测试代码
    from .sample_data_generator import generate_all_sample_data, DEPARTMENTS

    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}
    data = generate_all_sample_data(n_transfers=500, n_consultations=200)
    dept_stats = data["department_stats"]

    print("分析留院时间...")
    result = analyze_los(dept_stats, dept_names)

    print(format_los_report(result))

    # 输出JSON格式
    import json
    print("\n\nJSON输出:")
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))