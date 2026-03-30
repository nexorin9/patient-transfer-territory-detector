"""转科壁垒模式检测模块.

检测"只出不进"、"只进不出"、"转入延迟"、患者循环转科等壁垒异常模式。
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from .models import TransferRecord, BarrierReport


@dataclass
class OneWayBarrier:
    """单向流转壁垒."""
    dept_id: str
    dept_name: str
    barrier_type: str  # "only_out", "only_in", "dominant_out", "dominant_in"
    transfer_in: int = 0
    transfer_out: int = 0
    balance_ratio: float = 0.0  # 转入/转出比例（>0表示净转入，<0表示净转出）

    def to_dict(self) -> dict:
        return {
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
            "barrier_type": self.barrier_type,
            "transfer_in": self.transfer_in,
            "transfer_out": self.transfer_out,
            "balance_ratio": round(self.balance_ratio, 3)
        }


@dataclass
class TransferDelayInfo:
    """转科延迟信息."""
    dept_id: str
    dept_name: str
    avg_delay_hours: float = 0.0
    max_delay_hours: float = 0.0
    delay_count: int = 0  # 延迟(>24h)次数
    is_outlier: bool = False
    outlier_type: Optional[str] = None  # "slow_in", "slow_out"

    def to_dict(self) -> dict:
        return {
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
            "avg_delay_hours": round(self.avg_delay_hours, 2),
            "max_delay_hours": round(self.max_delay_hours, 2),
            "delay_count": self.delay_count,
            "is_outlier": self.is_outlier,
            "outlier_type": self.outlier_type
        }


@dataclass
class ReferralLoop:
    """患者循环转科记录."""
    patient_id: str
    loop_sequence: list  # 转科序列，如 ["D001", "D002", "D003", "D001"]
    loop_start_idx: int = 0  # 循环开始的索引
    transfer_ids: list = None  # 相关转科记录ID

    def __post_init__(self):
        if self.transfer_ids is None:
            self.transfer_ids = []

    def to_dict(self) -> dict:
        return {
            "patient_id": self.patient_id,
            "loop_sequence": self.loop_sequence,
            "loop_start_idx": self.loop_start_idx,
            "transfer_ids": self.transfer_ids
        }


def detect_one_way_barriers(
    transfers: list[TransferRecord],
    dept_names: dict[str, str],
    threshold_ratio: float = 0.2,  # 转入/转出比例低于此值视为壁垒
    dominant_in_threshold: float = 2.0  # 转入/转出比例高于此值视为只进不出
) -> list[OneWayBarrier]:
    """检测只出不进或只进不出的科室.

    Args:
        transfers: 转科记录列表
        dept_names: 科室ID到名称的映射
        threshold_ratio: 流转平衡阈值，低于此值视为异常

    Returns:
        OneWayBarrier 列表
    """
    # 统计每个科室的转入和转出次数（只统计接受的转科）
    transfer_in_count = defaultdict(int)
    transfer_out_count = defaultdict(int)

    for tr in transfers:
        if tr.accepted:
            transfer_out_count[tr.from_dept] += 1
            transfer_in_count[tr.to_dept] += 1

    # 检测壁垒
    barriers = []

    # 获取所有科室
    all_depts = set(transfer_in_count.keys()) | set(transfer_out_count.keys())

    for dept_id in all_depts:
        dept_in = transfer_in_count.get(dept_id, 0)
        dept_out = transfer_out_count.get(dept_id, 0)
        dept_name = dept_names.get(dept_id, dept_id)

        # 计算平衡比例：转入/转出（转出为1）
        if dept_out > 0:
            balance_ratio = (dept_in - dept_out) / dept_out
        elif dept_in > 0:
            balance_ratio = dept_in  # 只有转入没有转出，比例为正数
        else:
            balance_ratio = 0.0

        # 判断壁垒类型
        barrier_type = None

        # 只出不进（完全壁垒）
        if dept_in == 0 and dept_out > 0:
            barrier_type = "only_out"

        # 只进不出（完全壁垒）
        elif dept_out == 0 and dept_in > 0:
            barrier_type = "only_in"

        # dominant_out：转出远大于转入（比例低于阈值）
        elif balance_ratio < -threshold_ratio:
            barrier_type = "dominant_out"

        # dominant_in：转入远大于转出（比例高于阈值）
        elif balance_ratio > dominant_in_threshold:
            barrier_type = "dominant_in"

        if barrier_type:
            barriers.append(OneWayBarrier(
                dept_id=dept_id,
                dept_name=dept_name,
                barrier_type=barrier_type,
                transfer_in=dept_in,
                transfer_out=dept_out,
                balance_ratio=balance_ratio
            ))

    # 按壁垒严重程度排序（only_out > only_in > dominant_out > dominant_in）
    type_order = {"only_out": 0, "only_in": 1, "dominant_out": 2, "dominant_in": 3}
    barriers.sort(key=lambda x: (type_order.get(x.barrier_type, 4), -abs(x.balance_ratio)))

    return barriers


def detect_transfer_delay(
    transfers: list[TransferRecord],
    dept_names: dict[str, str],
    delay_threshold_hours: float = 24.0
) -> list[TransferDelayInfo]:
    """分析转科响应延迟异常.

    通过追踪同一患者前后两次转科的时间间隔来估算转科延迟。

    Args:
        transfers: 转科记录列表（按时间排序）
        dept_names: 科室ID到名称的映射
        delay_threshold_hours: 超过此时间视为延迟

    Returns:
        TransferDelayInfo 列表
    """
    # 按患者分组，追踪转科序列
    patient_transfers = defaultdict(list)

    for tr in transfers:
        if tr.accepted:
            patient_transfers[tr.patient_id].append(tr)

    # 排序每个患者的转科记录
    for patient_id in patient_transfers:
        patient_transfers[patient_id].sort(key=lambda x: x.transfer_time)

    # 计算每个科室的延迟情况
    # 延迟 = 下一条转科记录的时间 - 当前转科记录的时间 - 合理间隔（假设1小时）
    dept_delays = defaultdict(list)
    REASONABLE_GAP_HOURS = 1.0  # 两次转科间的合理间隔

    for patient_id, patient_recs in patient_transfers.items():
        for i in range(len(patient_recs) - 1):
            current = patient_recs[i]
            next_tr = patient_recs[i + 1]

            # 只有当前转科被接受且下一条也是接受的，才计入延迟统计
            if current.accepted and next_tr.accepted:
                # 延迟 = 实际间隔 - 合理间隔
                actual_gap = (next_tr.transfer_time - current.transfer_time).total_seconds() / 3600
                delay = actual_gap - REASONABLE_GAP_HOURS

                if delay > 0:
                    # 计入转出科室的延迟（转出后患者很久才到达下一科室）
                    dept_delays[current.from_dept].append(delay)

                # 也计入转入科室的延迟（患者很久才从原科室转出）
                dept_delays[next_tr.to_dept].append(delay)

    # 计算统计信息并检测异常
    delay_infos = []
    all_delays = []

    for dept_id, delays in dept_delays.items():
        if delays:
            all_delays.extend(delays)
            avg_delay = sum(delays) / len(delays)
            max_delay = max(delays)
            delay_count = sum(1 for d in delays if d > delay_threshold_hours)

            delay_infos.append(TransferDelayInfo(
                dept_id=dept_id,
                dept_name=dept_names.get(dept_id, dept_id),
                avg_delay_hours=avg_delay,
                max_delay_hours=max_delay,
                delay_count=delay_count
            ))

    # 计算异常值（Z-score方法）
    if len(all_delays) >= 3:
        mean_delay = sum(all_delays) / len(all_delays)
        variance = sum((d - mean_delay) ** 2 for d in all_delays) / len(all_delays)
        stdev_delay = variance ** 0.5

        if stdev_delay > 0:
            for info in delay_infos:
                z_score = (info.avg_delay_hours - mean_delay) / stdev_delay
                if z_score > 2.0 and info.avg_delay_hours > mean_delay:
                    info.is_outlier = True
                    info.outlier_type = "slow_in" if info.avg_delay_hours > mean_delay else "slow_out"

    # 按平均延迟排序
    delay_infos.sort(key=lambda x: -x.avg_delay_hours)

    return delay_infos


def detect_referral_loop(
    transfers: list[TransferRecord],
    min_loop_length: int = 3,  # 循环序列最小长度
    min_loop_count: int = 2   # 最小循环次数
) -> list[ReferralLoop]:
    """检测患者在多个科室间循环转圈但问题未解决的模式.

    算法：
    1. 对每个患者，按时间顺序追踪转科序列
    2. 检测序列中的最短循环模式（如 A->B->A 最小循环是 A->B）
    3. 如果同一个循环模式出现多次，说明患者在循环中

    Args:
        transfers: 转科记录列表
        min_loop_length: 循环序列最小长度
        min_loop_count: 最小循环次数（出现多少次才视为异常）

    Returns:
        ReferralLoop 列表
    """
    # 按患者分组
    patient_transfers = defaultdict(list)

    for tr in transfers:
        if tr.accepted:
            patient_transfers[tr.patient_id].append(tr)

    # 排序每个患者的转科记录
    for patient_id in patient_transfers:
        patient_transfers[patient_id].sort(key=lambda x: x.transfer_time)

    loops = []

    for patient_id, patient_recs in patient_transfers.items():
        if len(patient_recs) < min_loop_length:
            continue

        # 构建转科序列
        dept_sequence = [tr.to_dept for tr in patient_recs]  # 转入科室序列

        # 检测循环模式
        # 使用 Floyd 算法找最小循环
        # 简化方法：检测是否在最后阶段出现重复模式

        # 取最后几次转科来检测近期是否有循环
        window_size = min(6, len(patient_recs))  # 检查最近6次转科
        recent_recs = patient_recs[-window_size:]
        recent_depts = [tr.to_dept for tr in recent_recs]

        # 检测是否有循环（连续2次以上出现相同模式）
        loop_detected = _find_minimal_loop(recent_depts)

        if loop_detected:
            loop_seq, start_idx = loop_detected
            if len(loop_seq) >= min_loop_length:
                loops.append(ReferralLoop(
                    patient_id=patient_id,
                    loop_sequence=recent_depts,
                    loop_start_idx=start_idx,
                    transfer_ids=[tr.transfer_id for tr in recent_recs]
                ))

    return loops


def _find_minimal_loop(sequence: list) -> Optional[tuple[list, int]]:
    """在序列中查找最小循环模式.

    Args:
        sequence: 科室序列，如 ["D001", "D002", "D003", "D001", "D002", "D003"]

    Returns:
        (最小循环序列, 开始索引) 或 None
    """
    n = len(sequence)
    if n < 3:
        return None

    # 检测是否有循环模式
    # 简单算法：找到最短的重复子序列

    # 从长度2开始检测（最短的循环是 A->B->A）
    for loop_len in range(2, n // 2 + 1):
        # 检查是否可以形成完整的循环
        # 取序列的最后 loop_len*2 个元素，检查是否有重复模式
        check_len = loop_len * 2
        if check_len > n:
            continue

        recent = sequence[-check_len:]

        # 检查前半部分和后半部分是否相同
        first_half = recent[:loop_len]
        second_half = recent[loop_len:]

        if first_half == second_half:
            # 找到了循环！返回完整的循环序列和起始位置
            # 起始位置 = n - check_len
            return recent, n - check_len

    # 检查是否有简单的 A->B->A 模式（跨更长序列）
    for i in range(n - 2):
        for j in range(i + 1, n - 1):
            if sequence[i] == sequence[j]:
                # 找到了重复的科室，检查中间是否有其他科室
                middle = sequence[i+1:j]
                if len(middle) >= 1:
                    # 这可能是一个循环的开始
                    # 但我们需要验证这个模式是否重复
                    loop_pattern = sequence[i:j]
                    # 检查后续是否有相同的模式
                    remaining = sequence[j:]
                    if len(remaining) >= len(loop_pattern):
                        # 检查是否有重复
                        repetitions = len(remaining) // len(loop_pattern)
                        for r in range(2, repetitions + 1):
                            if remaining[:r*len(loop_pattern)] == loop_pattern * r:
                                return sequence[i:j+r*len(loop_pattern)], i

    return None


def detect_barriers(
    transfers: list[TransferRecord],
    dept_names: dict[str, str],
    delay_threshold_hours: float = 24.0,
    barrier_sensitivity: float = 0.5,
    dominant_in_threshold: float = 2.0,
    min_loop_length: int = 3,
    min_loop_count: int = 2
) -> BarrierReport:
    """综合转科壁垒检测.

    Args:
        transfers: 转科记录列表
        dept_names: 科室ID到名称的映射
        delay_threshold_hours: 延迟阈值（小时）
        barrier_sensitivity: 壁垒检测灵敏度 (0-1)
        dominant_in_threshold: 转入远大于转出的阈值比例
        min_loop_length: 循环转科最小循环长度
        min_loop_count: 循环转科最小循环次数

    Returns:
        BarrierReport 对象
    """
    # 检测单向壁垒
    one_way_barriers = detect_one_way_barriers(
        transfers, dept_names,
        threshold_ratio=barrier_sensitivity,
        dominant_in_threshold=dominant_in_threshold
    )

    # 检测转科延迟
    transfer_delays = detect_transfer_delay(transfers, dept_names, delay_threshold_hours)

    # 检测循环转科
    referral_loops = detect_referral_loop(
        transfers,
        min_loop_length=min_loop_length,
        min_loop_count=min_loop_count
    )

    # 构建壁垒报告
    report = BarrierReport(
        one_way_barriers=[b.to_dict() for b in one_way_barriers],
        transfer_delays=[d.to_dict() for d in transfer_delays],
        referral_loops=[l.to_dict() for l in referral_loops]
    )

    return report


def format_barrier_report(report: BarrierReport) -> str:
    """格式化壁垒检测报告（供CLI输出）.

    Args:
        report: 壁垒检测报告

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("\n" + "=" * 60)
    lines.append("转科壁垒检测报告")
    lines.append("=" * 60)

    # 单向壁垒
    if report.one_way_barriers:
        lines.append(f"\n【单向流转壁垒】共检测到 {len(report.one_way_barriers)} 个科室:")
        lines.append(f"{'科室':<12} {'类型':<15} {'转入':<6} {'转出':<6} {'平衡比'}")
        lines.append("-" * 60)

        type_names = {
            "only_out": "只出不进",
            "only_in": "只进不出",
            "dominant_out": "转入<转出",
            "dominant_in": "转入>转出"
        }

        for barrier in report.one_way_barriers:
            type_name = type_names.get(barrier["barrier_type"], barrier["barrier_type"])
            lines.append(
                f"{barrier['dept_name']:<12} "
                f"{type_name:<15} "
                f"{barrier['transfer_in']:<6} "
                f"{barrier['transfer_out']:<6} "
                f"{barrier['balance_ratio']:+.2f}"
            )
    else:
        lines.append("\n【单向流转壁垒】未检测到明显的单向壁垒")

    # 转科延迟
    if report.transfer_delays:
        outlier_delays = [d for d in report.transfer_delays if d.get("is_outlier", False)]
        lines.append(f"\n【转科延迟异常】共 {len(report.transfer_delays)} 个科室有延迟记录:")
        if outlier_delays:
            lines.append(f"  其中 {len(outlier_delays)} 个科室存在显著延迟异常:")
            lines.append(f"{'科室':<12} {'平均延迟(h)':<12} {'最长延迟(h)':<12} {'延迟次数':<8} {'异常标记'}")
            lines.append("-" * 60)
            for delay in outlier_delays[:10]:  # 只显示前10个
                lines.append(
                    f"{delay['dept_name']:<12} "
                    f"{delay['avg_delay_hours']:<12.1f} "
                    f"{delay['max_delay_hours']:<12.1f} "
                    f"{delay['delay_count']:<8} "
                    f"{delay['outlier_type']}"
                )
        else:
            lines.append(f"  未检测到显著延迟异常")
    else:
        lines.append("\n【转科延迟异常】数据不足以分析延迟模式")

    # 循环转科
    if report.referral_loops:
        lines.append(f"\n【循环转科告警】共检测到 {len(report.referral_loops)} 例循环转科:")
        lines.append(f"{'患者ID':<12} {'转科序列'}")
        lines.append("-" * 60)
        for loop in report.referral_loops[:10]:  # 只显示前10个
            seq_str = " -> ".join(loop["loop_sequence"][:6])
            if len(loop["loop_sequence"]) > 6:
                seq_str += " ..."
            lines.append(f"{loop['patient_id']:<12} {seq_str}")
    else:
        lines.append("\n【循环转科告警】未检测到明显的循环转科模式")

    lines.append("=" * 60)

    return "\n".join(lines)


if __name__ == "__main__":
    # 测试代码
    from .sample_data_generator import generate_transfer_records, DEPARTMENTS

    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}
    transfers = generate_transfer_records(500)

    print("检测单向壁垒...")
    barriers = detect_one_way_barriers(transfers, dept_names)
    print(f"发现 {len(barriers)} 个壁垒科室")

    print("\n检测转科延迟...")
    delays = detect_transfer_delay(transfers, dept_names)
    print(f"发现 {len(delays)} 个科室有延迟记录")

    print("\n检测循环转科...")
    loops = detect_referral_loop(transfers)
    print(f"发现 {len(loops)} 例循环转科")

    # 生成完整报告
    report = detect_barriers(transfers, dept_names)
    print(format_barrier_report(report))

    # 输出JSON格式
    import json
    print("\n\nJSON输出:")
    print(json.dumps({
        "one_way_barriers": report.one_way_barriers,
        "transfer_delays": report.transfer_delays,
        "referral_loops": report.referral_loops,
        "has_barriers": report.has_barriers()
    }, ensure_ascii=False, indent=2))