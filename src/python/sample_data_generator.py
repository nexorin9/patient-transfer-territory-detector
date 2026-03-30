"""Sample data generator for patient transfer analysis.

生成模拟患者流转数据，用于开发和测试。
包含20个科室、500条转科记录、200条会诊记录。
"""

import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .models import TransferRecord, Consultation, DepartmentStats


# 科室配置：ID、名称、是否是"领地保护"倾向科室
DEPARTMENTS = [
    {"id": "D001", "name": "心内科", "territorial": 0.9},
    {"id": "D002", "name": "神经内科", "territorial": 0.7},
    {"id": "D003", "name": "呼吸内科", "territorial": 0.3},
    {"id": "D004", "name": "消化内科", "territorial": 0.4},
    {"id": "D005", "name": "内分泌科", "territorial": 0.2},
    {"id": "D006", "name": "肾内科", "territorial": 0.5},
    {"id": "D007", "name": "血液内科", "territorial": 0.6},
    {"id": "D008", "name": "风湿免疫科", "territorial": 0.4},
    {"id": "D009", "name": "感染科", "territorial": 0.3},
    {"id": "D010", "name": "普外科", "territorial": 0.8},
    {"id": "D011", "name": "骨科", "territorial": 0.7},
    {"id": "D012", "name": "神经外科", "territorial": 0.85},
    {"id": "D013", "name": "泌尿外科", "territorial": 0.5},
    {"id": "D014", "name": "心外科", "territorial": 0.75},
    {"id": "D015", "name": "胸外科", "territorial": 0.6},
    {"id": "D016", "name": "ICU", "territorial": 0.2},
    {"id": "D017", "name": "急诊科", "territorial": 0.1},
    {"id": "D018", "name": "肿瘤科", "territorial": 0.4},
    {"id": "D019", "name": "康复科", "territorial": 0.3},
    {"id": "D020", "name": "老年科", "territorial": 0.25},
]

# 转科原因池
TRANSFER_REASONS = [
    "病情需要专科治疗",
    "患者要求转科",
    "床位调整",
    "手术前转到对应专科",
    "术后转到ICU观察",
    "疑难病例多学科会诊",
    "患者病情稳定后下转",
    "专科检查设备需求",
    "转科继续治疗",
    "家属要求",
]

# 随机种子（用于可重复生成）
random.seed(42)


def _random_datetime(start_days_ago: int = 365, end_days_ago: int = 1) -> datetime:
    """生成随机日期时间."""
    now = datetime.now()
    start = now - timedelta(days=start_days_ago)
    end = now - timedelta(days=end_days_ago)
    delta = end - start
    random_seconds = random.randint(0, int(delta.total_seconds()))
    return start + timedelta(seconds=random_seconds)


def generate_transfer_records(n: int = 500) -> list[TransferRecord]:
    """生成模拟转科记录.

    Args:
        n: 生成记录数量

    Returns:
        TransferRecord 列表
    """
    records = []
    patient_counter = 1

    # 预先生成患者ID列表（会有重复患者多次转科）
    patient_ids = [f"P{str(i).zfill(6)}" for i in range(1, 301)]

    for _ in range(n):
        # 随机选择转出和转入科室
        from_dept = random.choice(DEPARTMENTS)
        to_dept = random.choice([d for d in DEPARTMENTS if d["id"] != from_dept["id"]])

        # 根据转入科室的领地保护倾向，决定是否"接受"转科
        # 领地保护倾向高的科室拒绝率更高
        rejection_prob = to_dept["territorial"] * 0.6  # 最高60%拒绝率
        accepted = random.random() > rejection_prob

        patient_id = random.choice(patient_ids)
        transfer_time = _random_datetime()

        record = TransferRecord(
            patient_id=patient_id,
            from_dept=from_dept["id"],
            to_dept=to_dept["id"],
            transfer_time=transfer_time,
            reason=random.choice(TRANSFER_REASONS),
            accepted=accepted,
        )
        records.append(record)

    # 按时间排序
    records.sort(key=lambda r: r.transfer_time)
    return records


def generate_consultations(n: int = 200) -> list[Consultation]:
    """生成模拟会诊记录.

    Args:
        n: 生成记录数量

    Returns:
        Consultation 列表
    """
    consultations = []

    for _ in range(n):
        # 选择申请科室和目标科室
        requester = random.choice(DEPARTMENTS)
        target = random.choice([d for d in DEPARTMENTS if d["id"] != requester["id"]])

        request_time = _random_datetime()
        consultation_id = f"C{uuid.uuid4().hex[:10].upper()}"

        # 根据目标科室的领地保护倾向决定是否接受
        rejection_prob = target["territorial"] * 0.7  # 最高70%拒绝率
        accepted = random.random() > rejection_prob

        # 如果接受，生成响应时间（1-48小时内）
        response_time = None
        if accepted:
            hours_delay = random.randint(1, 48)
            response_time = request_time + timedelta(hours=hours_delay)
        else:
            # 拒绝的会诊，响应时间可能更长（72-168小时，即3-7天）
            hours_delay = random.randint(72, 168)
            response_time = request_time + timedelta(hours=hours_delay)

        consultation = Consultation(
            consultation_id=consultation_id,
            requester_dept=requester["id"],
            target_dept=target["id"],
            request_time=request_time,
            accepted=accepted,
            response_time=response_time,
        )
        consultations.append(consultation)

    # 按时间排序
    consultations.sort(key=lambda c: c.request_time)
    return consultations


def calculate_department_stats(
    transfers: list[TransferRecord],
    consultations: list[Consultation],
) -> dict[str, DepartmentStats]:
    """根据转科和会诊记录计算各科室统计数据.

    Args:
        transfers: 转科记录列表
        consultations: 会诊记录列表

    Returns:
        dept_id -> DepartmentStats 字典
    """
    stats: dict[str, DepartmentStats] = {}

    # 初始化所有科室
    for dept in DEPARTMENTS:
        stats[dept["id"]] = DepartmentStats(
            dept_id=dept["id"],
            name=dept["name"],
            admission_count=random.randint(100, 500),
        )

    # 统计转科
    for tr in transfers:
        if tr.from_dept in stats:
            stats[tr.from_dept].transfer_out_count += 1
        if tr.to_dept in stats and tr.accepted:
            stats[tr.to_dept].transfer_in_count += 1

    # 统计会诊
    for cons in consultations:
        if cons.requester_dept in stats:
            stats[cons.requester_dept].consultation_sent_count += 1
        if cons.target_dept in stats:
            stats[cons.target_dept].consultation_received_count += 1
            if not cons.accepted:
                stats[cons.target_dept].consultation_rejected_count += 1

    # 计算平均住院日（模拟数据）
    for dept_id, dept_stats in stats.items():
        # 基础住院日 + 随机波动 + 领地保护倾向影响（留人倾向会导致住院日变长）
        dept_info = next((d for d in DEPARTMENTS if d["id"] == dept_id), None)
        base_los = random.uniform(5, 15)
        territorial_adjustment = dept_info["territorial"] * 3 if dept_info else 0
        dept_stats.avg_los = round(base_los + territorial_adjustment, 1)

    return stats


def generate_all_sample_data(
    output_dir: Optional[str] = None,
    n_transfers: int = 500,
    n_consultations: int = 200,
) -> dict:
    """生成所有模拟数据并可选地保存到文件.

    Args:
        output_dir: 输出目录路径（如果为None则不保存文件）
        n_transfers: 转科记录数量
        n_consultations: 会诊记录数量

    Returns:
        包含所有生成数据的字典
    """
    transfers = generate_transfer_records(n_transfers)
    consultations = generate_consultations(n_consultations)
    dept_stats = calculate_department_stats(transfers, consultations)

    result = {
        "transfers": transfers,
        "consultations": consultations,
        "department_stats": dept_stats,
        "departments": DEPARTMENTS,
        "metadata": {
            "generated_at": datetime.now().isoformat(),
            "n_transfers": n_transfers,
            "n_consultations": n_consultations,
            "n_departments": len(DEPARTMENTS),
        },
    }

    # 保存到文件
    if output_dir:
        import json

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # 保存转科记录
        transfers_data = [
            {
                "patient_id": tr.patient_id,
                "from_dept": tr.from_dept,
                "to_dept": tr.to_dept,
                "transfer_time": tr.transfer_time.isoformat(),
                "reason": tr.reason,
                "accepted": tr.accepted,
                "transfer_id": tr.transfer_id,
            }
            for tr in transfers
        ]
        with open(output_path / "transfers.csv", "w", encoding="utf-8") as f:
            import csv

            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "patient_id",
                    "from_dept",
                    "to_dept",
                    "transfer_time",
                    "reason",
                    "accepted",
                    "transfer_id",
                ],
            )
            writer.writeheader()
            writer.writerows(transfers_data)

        # 保存会诊记录
        consultations_data = [
            {
                "consultation_id": c.consultation_id,
                "requester_dept": c.requester_dept,
                "target_dept": c.target_dept,
                "request_time": c.request_time.isoformat(),
                "accepted": c.accepted,
                "response_time": c.response_time.isoformat() if c.response_time else "",
            }
            for c in consultations
        ]
        with open(output_path / "consultations.csv", "w", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "consultation_id",
                    "requester_dept",
                    "target_dept",
                    "request_time",
                    "accepted",
                    "response_time",
                ],
            )
            writer.writeheader()
            writer.writerows(consultations_data)

        # 保存科室信息
        with open(output_path / "departments.json", "w", encoding="utf-8") as f:
            json.dump(DEPARTMENTS, f, ensure_ascii=False, indent=2)

    return result


def main():
    """Main CLI entry point for sample data generation."""
    import argparse
    import csv

    parser = argparse.ArgumentParser(description="生成模拟患者流转数据")
    parser.add_argument('--output-dir', '-o', help='输出目录路径')
    parser.add_argument('--n-transfers', '-n', type=int, default=500, help='转科记录数量')
    parser.add_argument('--n-consultations', '-c', type=int, default=200, help='会诊记录数量')
    parser.add_argument('--verbose', '-v', action='store_true', help='详细输出')

    args = parser.parse_args()

    # 生成数据
    data = generate_all_sample_data(
        output_dir=args.output_dir,
        n_transfers=args.n_transfers,
        n_consultations=args.n_consultations
    )

    print(f"生成完成:")
    print(f"  - 转科记录: {len(data['transfers'])} 条")
    print(f"  - 会诊记录: {len(data['consultations'])} 条")
    print(f"  - 科室数量: {len(data['departments'])} 个")

    # 统计拒绝率
    total_consultations = len(data["consultations"])
    rejected = sum(1 for c in data["consultations"] if not c.accepted)
    print(f"  - 会诊总拒绝率: {rejected/total_consultations*100:.1f}%")

    # 显示各科室统计
    print("\n科室统计:")
    for dept_id, stats in data["department_stats"].items():
        print(
            f"  {stats.name}: 转入{stats.transfer_in_count}/转出{stats.transfer_out_count}, "
            f"会诊拒绝率{stats.rejection_rate*100:.1f}%, 平均住院日{stats.avg_los:.1f}天"
        )


if __name__ == "__main__":
    main()
