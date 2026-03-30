"""流转障碍指数综合评分模块.

综合会诊拒绝率、转科壁垒、留院时间三个维度，计算科室"领地保护"综合指数。
"""

from dataclasses import dataclass
from typing import Optional

from .models import TerritoryIndex


@dataclass
class TerritoryIndexResult:
    """流转障碍指数综合评分结果."""
    territory_indices: list = None  # list of TerritoryIndex, sorted by overall_score descending
    weights: dict = None  # {"barrier_score": 0.3, "rejection_score": 0.4, "los_score": 0.3}
    total_departments: int = 0
    high_risk_depts: list = None  # 高度风险科室（综合指数 > 0.6）
    medium_risk_depts: list = None  # 中度风险科室（0.3 < 综合指数 <= 0.6）
    low_risk_depts: list = None  # 低风险科室（综合指数 <= 0.3）

    def __post_init__(self):
        if self.territory_indices is None:
            self.territory_indices = []
        if self.weights is None:
            self.weights = {"barrier_score": 0.3, "rejection_score": 0.4, "los_score": 0.3}
        if self.high_risk_depts is None:
            self.high_risk_depts = []
        if self.medium_risk_depts is None:
            self.medium_risk_depts = []
        if self.low_risk_depts is None:
            self.low_risk_depts = []

    def to_dict(self) -> dict:
        return {
            "territory_indices": [t.to_dict() for t in self.territory_indices],
            "weights": self.weights,
            "total_departments": self.total_departments,
            "high_risk_depts": self.high_risk_depts,
            "medium_risk_depts": self.medium_risk_depts,
            "low_risk_depts": self.low_risk_depts
        }


def _normalize_score(value: float, min_val: float, max_val: float) -> float:
    """将值归一化到 0-1 范围.

    Args:
        value: 原始值
        min_val: 最小值
        max_val: 最大值

    Returns:
        归一化后的值 (0-1)
    """
    if max_val <= min_val:
        return 0.0
    normalized = (value - min_val) / (max_val - min_val)
    return max(0.0, min(1.0, normalized))


def _calculate_barrier_score(
    dept_id: str,
    barrier_report: dict,
    barrier_severity_map: dict[str, float]
) -> float:
    """计算科室的壁垒得分 (0-1, higher = more territorial).

    Args:
        dept_id: 科室ID
        barrier_report: 壁垒检测报告
        barrier_severity_map: 壁垒类型到得分的映射

    Returns:
        壁垒得分 (0-1)
    """
    score = 0.0

    # 检查单向壁垒
    for barrier in barrier_report.get("one_way_barriers", []):
        if barrier.get("dept_id") == dept_id:
            barrier_type = barrier.get("barrier_type", "")
            severity = barrier_severity_map.get(barrier_type, 0.5)
            score = max(score, severity)

    # 检查转科延迟异常
    for delay in barrier_report.get("transfer_delays", []):
        if delay.get("dept_id") == dept_id and delay.get("is_outlier", False):
            # 延迟异常也增加壁垒得分
            score = max(score, 0.4)

    return min(1.0, score)


def _calculate_rejection_score(
    dept_id: str,
    consultation_result: dict
) -> float:
    """计算科室的会诊拒绝得分 (0-1, higher = more territorial).

    Args:
        dept_id: 科室ID
        consultation_result: 会诊分析结果

    Returns:
        会诊拒绝得分 (0-1)
    """
    dept_stats = consultation_result.get("department_stats", {})

    if dept_id not in dept_stats:
        return 0.0

    stats = dept_stats[dept_id]

    # 直接使用拒绝率作为得分
    rejection_rate = stats.get("rejection_rate", 0.0)

    # 如果是异常科室（被检测为outlier），给予额外权重
    if stats.get("is_outlier", False):
        outlier_type = stats.get("outlier_type", "")
        if outlier_type == "high_rejection" or outlier_type == "no_response":
            # 拒绝率异常高或完全无响应，得分直接拉满
            return 1.0
        elif outlier_type == "slow_response":
            # 响应慢但不是拒绝，也适当增加
            return min(1.0, rejection_rate * 1.5)

    return min(1.0, rejection_rate)


def _calculate_los_score(
    dept_id: str,
    los_result: dict
) -> float:
    """计算科室的留院时间得分 (0-1, higher = more territorial).

    Args:
        dept_id: 科室ID
        los_result: 留院时间分析结果

    Returns:
        留院时间得分 (0-1)
    """
    # 留院时间过长（比平均水平高出很多）意味着"留人"倾向
    department_los = los_result.get("department_los", {})
    distribution = los_result.get("distribution", {})

    if dept_id not in department_los:
        return 0.0

    avg_los = department_los.get(dept_id, 0.0)
    mean_value = distribution.get("mean", 0.0)
    std_dev = distribution.get("std_dev", 0.0)

    if std_dev <= 0:
        return 0.0

    # 计算 Z-score，然后转换为 0-1 得分
    z_score = (avg_los - mean_value) / std_dev

    # Z-score > 0 表示高于平均（留人倾向）
    # Z-score < 0 表示低于平均（放人倾向）
    # 将 Z-score 转换为 0-1 得分，使用 sigmoid 类似的平滑映射
    # Z-score = 0 -> 0.5, Z-score = 2 -> 0.88, Z-score = -2 -> 0.12
    if z_score >= 0:
        # 正向（留人）：使用线性映射到 0.5-1.0
        score = 0.5 + min(0.5, z_score * 0.2)
    else:
        # 负向（放人）：映射到 0.0-0.5
        score = 0.5 + max(-0.5, z_score * 0.2)

    return max(0.0, min(1.0, score))


def calculate_territory_index(
    barrier_report: dict,
    consultation_result: dict,
    los_result: dict,
    weights: Optional[dict] = None
) -> TerritoryIndexResult:
    """综合计算科室领地保护指数.

    Args:
        barrier_report: 壁垒检测报告（来自 barrier_detector.py）
        consultation_result: 会诊分析结果（来自 consultation_analyzer.py）
        los_result: 留院时间分析结果（来自 los_analyzer.py）
        weights: 权重配置，如 {"barrier_score": 0.3, "rejection_score": 0.4, "los_score": 0.3}

    Returns:
        TerritoryIndexResult 综合评分结果
    """
    # 默认权重
    if weights is None:
        weights = {"barrier_score": 0.3, "rejection_score": 0.4, "los_score": 0.3}

    # 壁垒类型严重程度映射
    barrier_severity_map = {
        "only_out": 1.0,  # 完全只出不进，最严重
        "only_in": 0.8,   # 完全只进不出
        "dominant_out": 0.6,  # 转出远大于转入
        "dominant_in": 0.4,   # 转入远大于转出
    }

    # 获取所有科室
    all_dept_ids = set()

    # 从壁垒报告获取科室
    for barrier in barrier_report.get("one_way_barriers", []):
        all_dept_ids.add(barrier.get("dept_id"))
    for delay in barrier_report.get("transfer_delays", []):
        all_dept_ids.add(delay.get("dept_id"))

    # 从会诊分析获取科室
    consultation_stats = consultation_result.get("department_stats", {})
    all_dept_ids.update(consultation_stats.keys())

    # 从LOS分析获取科室
    los_depts = los_result.get("department_los", {})
    all_dept_ids.update(los_depts.keys())

    # 计算每个科室的领地保护指数
    territory_indices = []

    for dept_id in all_dept_ids:
        # 获取科室名称（优先从会诊分析，其次从LOS分析）
        dept_name = None
        if dept_id in consultation_stats:
            dept_name = consultation_stats[dept_id].get("dept_name")
        if not dept_name and dept_id in los_result.get("barrier_correlations", []):
            for bc in los_result.get("barrier_correlations", []):
                if bc.get("dept_id") == dept_id:
                    dept_name = bc.get("dept_name")
                    break
        if not dept_name:
            # 从壁垒报告推断
            for barrier in barrier_report.get("one_way_barriers", []):
                if barrier.get("dept_id") == dept_id:
                    dept_name = barrier.get("dept_name")
                    break
            for delay in barrier_report.get("transfer_delays", []):
                if delay.get("dept_id") == dept_id and not dept_name:
                    dept_name = delay.get("dept_name")
                    break

        if not dept_name:
            dept_name = dept_id  # fallback

        # 计算三个维度的得分
        barrier_score = _calculate_barrier_score(dept_id, barrier_report, barrier_severity_map)
        rejection_score = _calculate_rejection_score(dept_id, consultation_result)
        los_score = _calculate_los_score(dept_id, los_result)

        # 计算综合得分
        overall_score = (
            barrier_score * weights.get("barrier_score", 0.3) +
            rejection_score * weights.get("rejection_score", 0.4) +
            los_score * weights.get("los_score", 0.3)
        )

        territory_indices.append(TerritoryIndex(
            dept_id=dept_id,
            dept_name=dept_name,
            overall_score=overall_score,
            barrier_score=barrier_score,
            rejection_score=rejection_score,
            los_score=los_score
        ))

    # 按综合得分降序排序
    territory_indices.sort(key=lambda x: -x.overall_score)

    # 分类风险等级
    high_risk = []
    medium_risk = []
    low_risk = []

    for ti in territory_indices:
        if ti.overall_score > 0.6:
            high_risk.append(ti.to_dict())
        elif ti.overall_score > 0.3:
            medium_risk.append(ti.to_dict())
        else:
            low_risk.append(ti.to_dict())

    return TerritoryIndexResult(
        territory_indices=territory_indices,
        weights=weights,
        total_departments=len(territory_indices),
        high_risk_depts=[t["dept_name"] for t in high_risk],
        medium_risk_depts=[t["dept_name"] for t in medium_risk],
        low_risk_depts=[t["dept_name"] for t in low_risk]
    )


def rank_departments(result: TerritoryIndexResult) -> list[dict]:
    """对科室按领地保护程度排序并返回排名报告.

    Args:
        result: TerritoryIndexResult 综合评分结果

    Returns:
        排序后的科室排名列表
    """
    ranking = []

    for rank, ti in enumerate(result.territory_indices, 1):
        risk_level = "低"
        if ti.overall_score > 0.6:
            risk_level = "高"
        elif ti.overall_score > 0.3:
            risk_level = "中"

        ranking.append({
            "rank": rank,
            "dept_id": ti.dept_id,
            "dept_name": ti.dept_name,
            "overall_score": round(ti.overall_score, 3),
            "barrier_score": round(ti.barrier_score, 3),
            "rejection_score": round(ti.rejection_score, 3),
            "los_score": round(ti.los_score, 3),
            "risk_level": risk_level
        })

    return ranking


def format_territory_report(result: TerritoryIndexResult) -> str:
    """格式化领地保护指数报告（供CLI输出）.

    Args:
        result: 领地保护指数结果

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("\n" + "=" * 70)
    lines.append("科室流转障碍指数（领地保护程度）综合评分报告")
    lines.append("=" * 70)

    # 权重配置
    lines.append(f"\n【评分权重】壁垒得分: {result.weights.get('barrier_score', 0):.0%}, "
                 f"拒绝得分: {result.weights.get('rejection_score', 0):.0%}, "
                 f"留院得分: {result.weights.get('los_score', 0):.0%}")

    # 风险等级分布
    lines.append(f"\n【风险等级分布】共 {result.total_departments} 个科室")
    lines.append(f"  高风险（综合指数 > 0.6）: {len(result.high_risk_depts)} 个")
    lines.append(f"  中风险（0.3 < 综合指数 <= 0.6）: {len(result.medium_risk_depts)} 个")
    lines.append(f"  低风险（综合指数 <= 0.3）: {len(result.low_risk_depts)} 个")

    # 高风险科室名单
    if result.high_risk_depts:
        lines.append(f"\n【高风险科室】需要重点关注:")
        for name in result.high_risk_depts:
            lines.append(f"  - {name}")

    # 排名表格
    lines.append(f"\n【科室排名】（按领地保护程度从高到低）")
    lines.append(f"{'排名':<4} {'科室':<12} {'综合指数':<10} {'壁垒分':<8} {'拒绝分':<8} {'留院分':<8} {'风险等级'}")
    lines.append("-" * 70)

    ranking = rank_departments(result)
    for item in ranking:
        risk_emoji = "🔴" if item["risk_level"] == "高" else ("⚠️" if item["risk_level"] == "中" else "🟢")
        lines.append(
            f"{item['rank']:<4} "
            f"{item['dept_name']:<12} "
            f"{item['overall_score']:<10.3f} "
            f"{item['barrier_score']:<8.3f} "
            f"{item['rejection_score']:<8.3f} "
            f"{item['los_score']:<8.3f} "
            f"{risk_emoji}{item['risk_level']}"
        )

    lines.append("=" * 70)

    return "\n".join(lines)


def _barrier_report_to_dict(report) -> dict:
    """将BarrierReport对象转换为字典格式.

    Args:
        report: BarrierReport对象或字典

    Returns:
        dict格式的壁垒报告
    """
    if isinstance(report, dict):
        return report
    # 如果是BarrierReport对象，手动转换
    return {
        "one_way_barriers": report.one_way_barriers if hasattr(report, 'one_way_barriers') else [],
        "transfer_delays": report.transfer_delays if hasattr(report, 'transfer_delays') else [],
        "referral_loops": report.referral_loops if hasattr(report, 'referral_loops') else []
    }


if __name__ == "__main__":
    # 测试代码
    from .sample_data_generator import generate_all_sample_data, DEPARTMENTS
    from .consultation_analyzer import analyze_consultations
    from .barrier_detector import detect_barriers
    from .los_analyzer import analyze_los

    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}
    data = generate_all_sample_data(n_transfers=500, n_consultations=200)

    print("分析会诊...")
    consultation_result = analyze_consultations(data["consultations"], dept_names)

    print("检测壁垒...")
    barrier_report = detect_barriers(data["transfers"], dept_names)
    # 转换为字典格式
    barrier_report_dict = _barrier_report_to_dict(barrier_report)

    print("分析留院时间...")
    los_result = analyze_los(data["department_stats"], dept_names, barrier_report_dict)

    print("计算领地保护指数...")
    result = calculate_territory_index(
        barrier_report=barrier_report_dict,
        consultation_result=consultation_result.to_dict(),
        los_result=los_result.to_dict()
    )

    print(format_territory_report(result))

    # 输出JSON格式
    import json
    print("\n\nJSON输出:")
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))