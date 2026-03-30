"""Data import adapter for HIS patient transfer and consultation records.

Supports flexible column mapping, multiple date formats, and comprehensive
data validation and summary statistics.
"""

import json
import pandas as pd
from pathlib import Path
from typing import Optional, Tuple, Dict, List, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum

from .models import TransferRecord, Consultation


class DateFormat(Enum):
    """支持的日期格式枚举."""
    ISO = "%Y-%m-%d"
    ISO_DATETIME = "%Y-%m-%d %H:%M:%S"
    CHINESE = "%Y/%m/%d"
    CHINESE_DATETIME = "%Y/%m/%d %H:%M:%S"
    CHINESE_SHORT = "%Y年%m月%d日"
    EXCEL = "%Y-%m-%d %H:%M:%S"  # Excel often uses this format
    AUTO = "auto"  # 自动检测


@dataclass
class ColumnMapping:
    """列名映射配置."""
    # 转科记录列映射
    transfer_patient_id: List[str] = field(default_factory=lambda: ["patient_id", "患者ID", "patientid", "病人ID"])
    transfer_from_dept: List[str] = field(default_factory=lambda: ["from_dept", "转出科室", "source_dept", "转出科室编码"])
    transfer_to_dept: List[str] = field(default_factory=lambda: ["to_dept", "转入科室", "target_dept", "转入科室编码"])
    transfer_time: List[str] = field(default_factory=lambda: ["transfer_time", "转科时间", "transfertime", "转科日期时间"])
    transfer_reason: List[str] = field(default_factory=lambda: ["reason", "转科原因", "reason_text", "备注"])
    transfer_accepted: List[str] = field(default_factory=lambda: ["accepted", "是否接收", "is_accepted", "接收状态"])

    # 会诊记录列映射
    consultation_id: List[str] = field(default_factory=lambda: ["consultation_id", "会诊ID", "consultationid"])
    consultation_requester: List[str] = field(default_factory=lambda: ["requester_dept", "申请科室", "request_dept", "申请人科室"])
    consultation_target: List[str] = field(default_factory=lambda: ["target_dept", "目标科室", "会诊科室", "consult_dept"])
    consultation_request_time: List[str] = field(default_factory=lambda: ["request_time", "申请时间", "requesttime", "会诊申请时间"])
    consultation_accepted: List[str] = field(default_factory=lambda: ["accepted", "是否接收", "is_accepted", "会诊状态"])
    consultation_response_time: List[str] = field(default_factory=lambda: ["response_time", "响应时间", "responsetime", "会诊响应时间"])


@dataclass
class ValidationError:
    """验证错误信息."""
    row: int
    column: str
    value: Any
    error_type: str  # "missing", "type_error", "range_error", "format_error"
    message: str


@dataclass
class ValidationResult:
    """验证结果."""
    is_valid: bool
    total_rows: int
    valid_rows: int
    error_rows: int
    errors: List[ValidationError]
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "error_rows": self.error_rows,
            "errors": [
                {
                    "row": e.row,
                    "column": e.column,
                    "value": str(e.value),
                    "error_type": e.error_type,
                    "message": e.message
                }
                for e in self.errors
            ],
            "warnings": self.warnings
        }


@dataclass
class DataSummary:
    """数据摘要统计."""
    total_records: int
    date_range: Tuple[datetime, datetime] | None
    unique_patients: int
    unique_departments: int
    department_counts: Dict[str, int]
    monthly_distribution: Dict[str, int]
    acceptance_rate: float
    missing_data_summary: Dict[str, int]

    def to_dict(self) -> dict:
        return {
            "total_records": self.total_records,
            "date_range": {
                "start": self.date_range[0].strftime("%Y-%m-%d") if self.date_range else None,
                "end": self.date_range[1].strftime("%Y-%m-%d") if self.date_range else None
            },
            "unique_patients": self.unique_patients,
            "unique_departments": self.unique_departments,
            "department_counts": self.department_counts,
            "monthly_distribution": self.monthly_distribution,
            "acceptance_rate": round(self.acceptance_rate, 3) if self.acceptance_rate else None,
            "missing_data_summary": self.missing_data_summary
        }


def _find_column(df_columns: List[str], possible_names: List[str]) -> str | None:
    """在 DataFrame 列中查找匹配的列名（不区分大小写）.

    Args:
        df_columns: DataFrame 的列名列表
        possible_names: 可能的列名列表

    Returns:
        匹配的列名或 None
    """
    df_columns_lower = {col.lower(): col for col in df_columns}
    for name in possible_names:
        if name.lower() in df_columns_lower:
            return df_columns_lower[name.lower()]
    return None


def _parse_date(value: Any, date_formats: List[str] = None) -> datetime | None:
    """解析日期值，支持多种格式.

    Args:
        value: 日期值
        date_formats: 尝试的日期格式列表

    Returns:
        解析后的 datetime 对象或 None
    """
    if pd.isna(value):
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, (int, float)):
        # 尝试作为 Excel 日期序列号处理
        try:
            return pd.Timestamp('1899-12-30') + timedelta(days=int(value))
        except:
            return None

    if not isinstance(value, str):
        value = str(value)

    if date_formats is None:
        date_formats = [
            "%Y-%m-%d",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d",
            "%Y/%m/%d %H:%M:%S",
            "%Y年%m月%d日",
            "%Y年%m月%d日 %H时%M分%S秒",
            "%Y-%m-%d %H:%M",
            "%Y/%m/%d %H:%M",
        ]

    for fmt in date_formats:
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue

    # 尝试 pandas 自动解析
    try:
        return pd.to_datetime(value).to_pydatetime()
    except:
        return None


class TransferDataAdapter:
    """转科数据适配器，支持灵活列映射和数据验证."""

    def __init__(self, column_mapping: ColumnMapping = None):
        self.column_mapping = column_mapping or ColumnMapping()
        self._df: Optional[pd.DataFrame] = None
        self._column_map: Dict[str, str] = {}  # 标准化列名 -> 实际列名

    def load(self, file_path: str, date_formats: List[str] = None) -> pd.DataFrame:
        """加载转科数据文件.

        Args:
            file_path: 文件路径
            date_formats: 日期格式列表

        Returns:
            加载的 DataFrame
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"数据文件不存在: {file_path}")

        suffix = path.suffix.lower()
        if suffix == '.csv':
            self._df = pd.read_csv(file_path)
        elif suffix in ['.xlsx', '.xls']:
            self._df = pd.read_excel(file_path)
        elif suffix == '.json':
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list):
                self._df = pd.DataFrame(data)
            else:
                self._df = pd.DataFrame([data])
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

        self._map_columns()
        return self._df

    def _map_columns(self) -> None:
        """将实际列名映射到标准化列名."""
        if self._df is None:
            return

        self._column_map = {}

        # 转科记录列映射
        patient_id_col = _find_column(list(self._df.columns), self.column_mapping.transfer_patient_id)
        if patient_id_col:
            self._column_map['patient_id'] = patient_id_col

        from_dept_col = _find_column(list(self._df.columns), self.column_mapping.transfer_from_dept)
        if from_dept_col:
            self._column_map['from_dept'] = from_dept_col

        to_dept_col = _find_column(list(self._df.columns), self.column_mapping.transfer_to_dept)
        if to_dept_col:
            self._column_map['to_dept'] = to_dept_col

        time_col = _find_column(list(self._df.columns), self.column_mapping.transfer_time)
        if time_col:
            self._column_map['transfer_time'] = time_col

        reason_col = _find_column(list(self._df.columns), self.column_mapping.transfer_reason)
        if reason_col:
            self._column_map['reason'] = reason_col

        accepted_col = _find_column(list(self._df.columns), self.column_mapping.transfer_accepted)
        if accepted_col:
            self._column_map['accepted'] = accepted_col

    def validate(self, df: pd.DataFrame = None) -> ValidationResult:
        """验证转科数据.

        Args:
            df: 要验证的 DataFrame（如果为 None，使用当前加载的 DataFrame）

        Returns:
            验证结果
        """
        if df is None:
            df = self._df

        if df is None or len(df) == 0:
            return ValidationResult(
                is_valid=False,
                total_rows=0,
                valid_rows=0,
                error_rows=0,
                errors=[],
                warnings=["数据为空"]
            )

        errors: List[ValidationError] = []
        warnings: List[str] = []

        # 检查必需列
        required_mapped = ['patient_id', 'from_dept', 'to_dept', 'transfer_time', 'accepted']
        missing_cols = [col for col in required_mapped if col not in self._column_map]
        if missing_cols:
            warnings.append(f"部分列未找到映射: {missing_cols}")

        # 数据验证
        for idx, row in df.iterrows():
            row_errors = []

            # 必需字段检查
            for std_col in ['patient_id', 'from_dept', 'to_dept']:
                if std_col in self._column_map:
                    actual_col = self._column_map[std_col]
                    if pd.isna(row.get(actual_col)):
                        row_errors.append(ValidationError(
                            row=idx,
                            column=actual_col,
                            value=None,
                            error_type="missing",
                            message=f"缺少必需字段: {std_col}"
                        ))

            # 日期验证
            if 'transfer_time' in self._column_map:
                actual_col = self._column_map['transfer_time']
                date_val = row.get(actual_col)
                parsed_date = _parse_date(date_val)
                if parsed_date is None and not pd.isna(date_val):
                    row_errors.append(ValidationError(
                        row=idx,
                        column=actual_col,
                        value=date_val,
                        error_type="format_error",
                        message=f"日期格式错误: {date_val}"
                    ))
                elif parsed_date:
                    # 检查日期范围（不早于2000年，不晚于当前日期+1天）
                    if parsed_date.year < 2000 or parsed_date > datetime.now() + timedelta(days=1):
                        row_errors.append(ValidationError(
                            row=idx,
                            column=actual_col,
                            value=date_val,
                            error_type="range_error",
                            message=f"日期超出合理范围: {parsed_date}"
                        ))

            # accepted 字段类型验证
            if 'accepted' in self._column_map:
                actual_col = self._column_map['accepted']
                accepted_val = row.get(actual_col)
                if not pd.isna(accepted_val):
                    if isinstance(accepted_val, bool):
                        pass
                    elif isinstance(accepted_val, (int, float)):
                        if accepted_val not in [0, 1, 0.0, 1.0]:
                            row_errors.append(ValidationError(
                                row=idx,
                                column=actual_col,
                                value=accepted_val,
                                error_type="type_error",
                                message=f"accepted 值应为 0/1 或 true/false: {accepted_val}"
                            ))
                    elif isinstance(accepted_val, str):
                        if accepted_val.lower() not in ['true', 'false', '0', '1', '是', '否', '接收', '拒绝']:
                            row_errors.append(ValidationError(
                                row=idx,
                                column=actual_col,
                                value=accepted_val,
                                error_type="type_error",
                                message=f"accepted 值无效: {accepted_val}"
                            ))

            errors.extend(row_errors)

        error_rows = len(set(e.row for e in errors))
        return ValidationResult(
            is_valid=len(errors) == 0,
            total_rows=len(df),
            valid_rows=len(df) - error_rows,
            error_rows=error_rows,
            errors=errors[:100],  # 限制错误数量
            warnings=warnings
        )

    def to_records(self, df: pd.DataFrame = None) -> List[TransferRecord]:
        """将 DataFrame 转换为 TransferRecord 列表.

        Args:
            df: 要转换的 DataFrame（如果为 None，使用当前加载的 DataFrame）

        Returns:
            TransferRecord 列表
        """
        if df is None:
            df = self._df

        if df is None:
            return []

        records = []
        for _, row in df.iterrows():
            try:
                # 获取映射后的值
                patient_id = str(row.get(self._column_map.get('patient_id', ''), ''))
                from_dept = str(row.get(self._column_map.get('from_dept', ''), ''))
                to_dept = str(row.get(self._column_map.get('to_dept', ''), ''))

                time_val = row.get(self._column_map.get('transfer_time', ''))
                transfer_time = _parse_date(time_val) or datetime.now()

                reason_val = row.get(self._column_map.get('reason', ''), '')
                reason = str(reason_val) if pd.notna(reason_val) else ''

                accepted_val = row.get(self._column_map.get('accepted', ''), False)
                if isinstance(accepted_val, str):
                    accepted = accepted_val.lower() in ['true', '1', '是', '接收']
                else:
                    accepted = bool(accepted_val)

                records.append(TransferRecord(
                    patient_id=patient_id,
                    from_dept=from_dept,
                    to_dept=to_dept,
                    transfer_time=transfer_time,
                    reason=reason,
                    accepted=accepted
                ))
            except Exception as e:
                # 跳过无效行
                continue

        return records

    def summary(self, df: pd.DataFrame = None) -> DataSummary:
        """生成数据摘要统计.

        Args:
            df: 要统计的 DataFrame（如果为 None，使用当前加载的 DataFrame）

        Returns:
            数据摘要
        """
        if df is None:
            df = self._df

        if df is None or len(df) == 0:
            return DataSummary(
                total_records=0,
                date_range=None,
                unique_patients=0,
                unique_departments=0,
                department_counts={},
                monthly_distribution={},
                acceptance_rate=None,
                missing_data_summary={}
            )

        # 收集数据
        patient_col = self._column_map.get('patient_id')
        from_dept_col = self._column_map.get('from_dept')
        to_dept_col = self._column_map.get('to_dept')
        time_col = self._column_map.get('transfer_time')
        accepted_col = self._column_map.get('accepted')

        patients = df[patient_col].dropna().unique().tolist() if patient_col else []
        from_depts = df[from_dept_col].dropna().unique().tolist() if from_dept_col else []
        to_depts = df[to_dept_col].dropna().unique().tolist() if to_dept_col else []
        all_depts = list(set(from_depts + to_depts))

        # 日期范围
        date_range = None
        if time_col:
            dates = []
            for val in df[time_col]:
                parsed = _parse_date(val)
                if parsed:
                    dates.append(parsed)
            if dates:
                date_range = (min(dates), max(dates))

        # 科室流转统计
        dept_counts: Dict[str, int] = {}
        if from_dept_col:
            for dept in df[from_dept_col].dropna():
                dept_counts[str(dept)] = dept_counts.get(str(dept), 0) + 1

        # 月度分布
        monthly_dist: Dict[str, int] = {}
        if time_col:
            for val in df[time_col]:
                parsed = _parse_date(val)
                if parsed:
                    month_key = parsed.strftime("%Y-%m")
                    monthly_dist[month_key] = monthly_dist.get(month_key, 0) + 1

        # 接收率
        acceptance_rate = None
        if accepted_col:
            accepted_values = df[accepted_col].dropna()
            if len(accepted_values) > 0:
                true_count = 0
                for val in accepted_values:
                    if isinstance(val, bool):
                        true_count += int(val)
                    elif isinstance(val, (int, float)):
                        true_count += int(val)
                    elif isinstance(val, str):
                        if val.lower() in ['true', '1', '是', '接收']:
                            true_count += 1
                acceptance_rate = true_count / len(accepted_values)

        # 缺失数据统计
        missing_summary: Dict[str, int] = {}
        for col in df.columns:
            missing_count = df[col].isna().sum()
            if missing_count > 0:
                missing_summary[col] = int(missing_count)

        return DataSummary(
            total_records=len(df),
            date_range=date_range,
            unique_patients=len(patients),
            unique_departments=len(all_depts),
            department_counts=dept_counts,
            monthly_distribution=monthly_dist,
            acceptance_rate=acceptance_rate,
            missing_data_summary=missing_summary
        )


class ConsultationDataAdapter:
    """会诊数据适配器，支持灵活列映射和数据验证."""

    def __init__(self, column_mapping: ColumnMapping = None):
        self.column_mapping = column_mapping or ColumnMapping()
        self._df: Optional[pd.DataFrame] = None
        self._column_map: Dict[str, str] = {}

    def load(self, file_path: str, date_formats: List[str] = None) -> pd.DataFrame:
        """加载会诊数据文件.

        Args:
            file_path: 文件路径
            date_formats: 日期格式列表

        Returns:
            加载的 DataFrame
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"数据文件不存在: {file_path}")

        suffix = path.suffix.lower()
        if suffix == '.csv':
            self._df = pd.read_csv(file_path)
        elif suffix in ['.xlsx', '.xls']:
            self._df = pd.read_excel(file_path)
        elif suffix == '.json':
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list):
                self._df = pd.DataFrame(data)
            else:
                self._df = pd.DataFrame([data])
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

        self._map_columns()
        return self._df

    def _map_columns(self) -> None:
        """将实际列名映射到标准化列名."""
        if self._df is None:
            return

        self._column_map = {}

        consultation_id_col = _find_column(list(self._df.columns), self.column_mapping.consultation_id)
        if consultation_id_col:
            self._column_map['consultation_id'] = consultation_id_col

        requester_col = _find_column(list(self._df.columns), self.column_mapping.consultation_requester)
        if requester_col:
            self._column_map['requester_dept'] = requester_col

        target_col = _find_column(list(self._df.columns), self.column_mapping.consultation_target)
        if target_col:
            self._column_map['target_dept'] = target_col

        request_time_col = _find_column(list(self._df.columns), self.column_mapping.consultation_request_time)
        if request_time_col:
            self._column_map['request_time'] = request_time_col

        accepted_col = _find_column(list(self._df.columns), self.column_mapping.consultation_accepted)
        if accepted_col:
            self._column_map['accepted'] = accepted_col

        response_time_col = _find_column(list(self._df.columns), self.column_mapping.consultation_response_time)
        if response_time_col:
            self._column_map['response_time'] = response_time_col

    def validate(self, df: pd.DataFrame = None) -> ValidationResult:
        """验证会诊数据.

        Args:
            df: 要验证的 DataFrame（如果为 None，使用当前加载的 DataFrame）

        Returns:
            验证结果
        """
        if df is None:
            df = self._df

        if df is None or len(df) == 0:
            return ValidationResult(
                is_valid=False,
                total_rows=0,
                valid_rows=0,
                error_rows=0,
                errors=[],
                warnings=["数据为空"]
            )

        errors: List[ValidationError] = []
        warnings: List[str] = []

        # 检查必需列
        required_mapped = ['consultation_id', 'requester_dept', 'target_dept', 'request_time', 'accepted']
        missing_cols = [col for col in required_mapped if col not in self._column_map]
        if missing_cols:
            warnings.append(f"部分列未找到映射: {missing_cols}")

        # 数据验证
        for idx, row in df.iterrows():
            row_errors = []

            # 必需字段检查
            for std_col in ['consultation_id', 'requester_dept', 'target_dept', 'request_time']:
                if std_col in self._column_map:
                    actual_col = self._column_map[std_col]
                    if pd.isna(row.get(actual_col)):
                        row_errors.append(ValidationError(
                            row=idx,
                            column=actual_col,
                            value=None,
                            error_type="missing",
                            message=f"缺少必需字段: {std_col}"
                        ))

            # 日期验证
            if 'request_time' in self._column_map:
                actual_col = self._column_map['request_time']
                date_val = row.get(actual_col)
                parsed_date = _parse_date(date_val)
                if parsed_date is None and not pd.isna(date_val):
                    row_errors.append(ValidationError(
                        row=idx,
                        column=actual_col,
                        value=date_val,
                        error_type="format_error",
                        message=f"日期格式错误: {date_val}"
                    ))

            # accepted 字段类型验证
            if 'accepted' in self._column_map:
                actual_col = self._column_map['accepted']
                accepted_val = row.get(actual_col)
                if not pd.isna(accepted_val):
                    if isinstance(accepted_val, str):
                        if accepted_val.lower() not in ['true', 'false', '0', '1', '是', '否', '接收', '拒绝', '同意', '不同意']:
                            row_errors.append(ValidationError(
                                row=idx,
                                column=actual_col,
                                value=accepted_val,
                                error_type="type_error",
                                message=f"accepted 值无效: {accepted_val}"
                            ))

            errors.extend(row_errors)

        error_rows = len(set(e.row for e in errors))
        return ValidationResult(
            is_valid=len(errors) == 0,
            total_rows=len(df),
            valid_rows=len(df) - error_rows,
            error_rows=error_rows,
            errors=errors[:100],
            warnings=warnings
        )

    def to_records(self, df: pd.DataFrame = None) -> List[Consultation]:
        """将 DataFrame 转换为 Consultation 列表.

        Args:
            df: 要转换的 DataFrame（如果为 None，使用当前加载的 DataFrame）

        Returns:
            Consultation 列表
        """
        if df is None:
            df = self._df

        if df is None:
            return []

        records = []
        for _, row in df.iterrows():
            try:
                consultation_id = str(row.get(self._column_map.get('consultation_id', ''), ''))
                requester_dept = str(row.get(self._column_map.get('requester_dept', ''), ''))
                target_dept = str(row.get(self._column_map.get('target_dept', ''), ''))

                request_time_val = row.get(self._column_map.get('request_time', ''))
                request_time = _parse_date(request_time_val) or datetime.now()

                accepted_val = row.get(self._column_map.get('accepted', ''), False)
                if isinstance(accepted_val, str):
                    accepted = accepted_val.lower() in ['true', '1', '是', '接收', '同意']
                else:
                    accepted = bool(accepted_val)

                response_time = None
                if 'response_time' in self._column_map:
                    response_val = row.get(self._column_map['response_time'])
                    if pd.notna(response_val):
                        response_time = _parse_date(response_val)

                records.append(Consultation(
                    consultation_id=consultation_id,
                    requester_dept=requester_dept,
                    target_dept=target_dept,
                    request_time=request_time,
                    accepted=accepted,
                    response_time=response_time
                ))
            except Exception:
                continue

        return records

    def summary(self, df: pd.DataFrame = None) -> DataSummary:
        """生成数据摘要统计.

        Args:
            df: 要统计的 DataFrame（如果为 None，使用当前加载的 DataFrame）

        Returns:
            数据摘要
        """
        if df is None:
            df = self._df

        if df is None or len(df) == 0:
            return DataSummary(
                total_records=0,
                date_range=None,
                unique_patients=0,
                unique_departments=0,
                department_counts={},
                monthly_distribution={},
                acceptance_rate=None,
                missing_data_summary={}
            )

        requester_col = self._column_map.get('requester_dept')
        target_col = self._column_map.get('target_dept')
        time_col = self._column_map.get('request_time')
        accepted_col = self._column_map.get('accepted')

        requester_depts = df[requester_col].dropna().unique().tolist() if requester_col else []
        target_depts = df[target_col].dropna().unique().tolist() if target_col else []
        all_depts = list(set(requester_depts + target_depts))

        # 日期范围
        date_range = None
        if time_col:
            dates = []
            for val in df[time_col]:
                parsed = _parse_date(val)
                if parsed:
                    dates.append(parsed)
            if dates:
                date_range = (min(dates), max(dates))

        # 科室统计
        dept_counts: Dict[str, int] = {}
        if requester_col:
            for dept in df[requester_col].dropna():
                dept_counts[str(dept)] = dept_counts.get(str(dept), 0) + 1

        # 月度分布
        monthly_dist: Dict[str, int] = {}
        if time_col:
            for val in df[time_col]:
                parsed = _parse_date(val)
                if parsed:
                    month_key = parsed.strftime("%Y-%m")
                    monthly_dist[month_key] = monthly_dist.get(month_key, 0) + 1

        # 接收率
        acceptance_rate = None
        if accepted_col:
            accepted_values = df[accepted_col].dropna()
            if len(accepted_values) > 0:
                true_count = 0
                for val in accepted_values:
                    if isinstance(val, bool):
                        true_count += int(val)
                    elif isinstance(val, (int, float)):
                        true_count += int(val)
                    elif isinstance(val, str):
                        if val.lower() in ['true', '1', '是', '接收', '同意']:
                            true_count += 1
                acceptance_rate = true_count / len(accepted_values)

        # 缺失数据统计
        missing_summary: Dict[str, int] = {}
        for col in df.columns:
            missing_count = df[col].isna().sum()
            if missing_count > 0:
                missing_summary[col] = int(missing_count)

        return DataSummary(
            total_records=len(df),
            date_range=date_range,
            unique_patients=0,  # 会诊数据没有 patient_id
            unique_departments=len(all_depts),
            department_counts=dept_counts,
            monthly_distribution=monthly_dist,
            acceptance_rate=acceptance_rate,
            missing_data_summary=missing_summary
        )


def load_transfer_records(
    file_path: str,
    column_mapping: ColumnMapping = None,
    validate: bool = True
) -> Tuple[List[TransferRecord], ValidationResult]:
    """便捷函数：加载转科记录.

    Args:
        file_path: 转科记录文件路径
        column_mapping: 列名映射配置
        validate: 是否进行数据验证

    Returns:
        (TransferRecord 列表, 验证结果) 元组
    """
    adapter = TransferDataAdapter(column_mapping)
    df = adapter.load(file_path)
    validation_result = adapter.validate(df) if validate else ValidationResult(
        is_valid=True,
        total_rows=len(df),
        valid_rows=len(df),
        error_rows=0,
        errors=[]
    )
    records = adapter.to_records(df)
    return records, validation_result


def load_consultations(
    file_path: str,
    column_mapping: ColumnMapping = None,
    validate: bool = True
) -> Tuple[List[Consultation], ValidationResult]:
    """便捷函数：加载会诊记录.

    Args:
        file_path: 会诊记录文件路径
        column_mapping: 列名映射配置
        validate: 是否进行数据验证

    Returns:
        (Consultation 列表, 验证结果) 元组
    """
    adapter = ConsultationDataAdapter(column_mapping)
    df = adapter.load(file_path)
    validation_result = adapter.validate(df) if validate else ValidationResult(
        is_valid=True,
        total_rows=len(df),
        valid_rows=len(df),
        error_rows=0,
        errors=[]
    )
    records = adapter.to_records(df)
    return records, validation_result


def data_summary(
    transfer_file: str = None,
    consultation_file: str = None,
    column_mapping: ColumnMapping = None
) -> Dict[str, Any]:
    """便捷函数：生成数据摘要.

    Args:
        transfer_file: 转科记录文件路径
        consultation_file: 会诊记录文件路径
        column_mapping: 列名映射配置

    Returns:
        包含转科和会诊数据摘要的字典
    """
    result: Dict[str, Any] = {}

    if transfer_file:
        try:
            adapter = TransferDataAdapter(column_mapping)
            adapter.load(transfer_file)
            result['transfer'] = adapter.summary().to_dict()
        except Exception as e:
            result['transfer'] = {"error": str(e)}

    if consultation_file:
        try:
            adapter = ConsultationDataAdapter(column_mapping)
            adapter.load(consultation_file)
            result['consultation'] = adapter.summary().to_dict()
        except Exception as e:
            result['consultation'] = {"error": str(e)}

    return result
