"""Data loader for patient transfer records and consultations."""

import json
import pandas as pd
from pathlib import Path
from typing import Optional, Tuple
from datetime import datetime

from .models import TransferRecord, Consultation


class DataLoader:
    """数据加载器基类，支持多种数据格式."""

    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        self._df: Optional[pd.DataFrame] = None

    def load(self) -> pd.DataFrame:
        """加载数据文件."""
        if not self.file_path.exists():
            raise FileNotFoundError(f"数据文件不存在: {self.file_path}")

        suffix = self.file_path.suffix.lower()

        if suffix == '.csv':
            self._df = pd.read_csv(self.file_path)
        elif suffix in ['.xlsx', '.xls']:
            self._df = pd.read_excel(self.file_path)
        elif suffix == '.json':
            self._df = pd.read_json(self.file_path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

        return self._df

    @property
    def dataframe(self) -> pd.DataFrame:
        """获取已加载的 DataFrame."""
        if self._df is None:
            self.load()
        return self._df

    def validate_columns(self, required_columns: list) -> Tuple[bool, list]:
        """验证必需列是否存在."""
        if self._df is None:
            self.load()

        missing = [col for col in required_columns if col not in self._df.columns]
        return len(missing) == 0, missing

    def summary(self) -> dict:
        """返回数据摘要."""
        if self._df is None:
            self.load()

        return {
            "file_path": str(self.file_path),
            "row_count": len(self._df),
            "columns": list(self._df.columns),
            "dtypes": {col: str(dtype) for col, dtype in self._df.dtypes.items()}
        }


class TransferRecordLoader(DataLoader):
    """转科记录加载器."""

    REQUIRED_COLUMNS = ['patient_id', 'from_dept', 'to_dept', 'transfer_time', 'reason', 'accepted']

    def load_records(self) -> list[TransferRecord]:
        """加载转科记录列表."""
        if self._df is None:
            self.load()

        valid, missing = self.validate_columns(self.REQUIRED_COLUMNS)
        if not valid:
            raise ValueError(f"转科记录缺少必需列: {missing}")

        records = []
        for _, row in self._df.iterrows():
            transfer_time = row['transfer_time']
            if isinstance(transfer_time, str):
                transfer_time = pd.to_datetime(transfer_time)
            elif not isinstance(transfer_time, datetime):
                transfer_time = pd.to_datetime(transfer_time)

            records.append(TransferRecord(
                patient_id=str(row['patient_id']),
                from_dept=str(row['from_dept']),
                to_dept=str(row['to_dept']),
                transfer_time=transfer_time,
                reason=str(row['reason']) if pd.notna(row.get('reason')) else '',
                accepted=bool(row['accepted'])
            ))

        return records


class ConsultationLoader(DataLoader):
    """会诊记录加载器."""

    REQUIRED_COLUMNS = ['consultation_id', 'requester_dept', 'target_dept', 'request_time', 'accepted']

    def load_records(self) -> list[Consultation]:
        """加载会诊记录列表."""
        if self._df is None:
            self.load()

        valid, missing = self.validate_columns(self.REQUIRED_COLUMNS)
        if not valid:
            raise ValueError(f"会诊记录缺少必需列: {missing}")

        records = []
        for _, row in self._df.iterrows():
            request_time = row['request_time']
            if isinstance(request_time, str):
                request_time = pd.to_datetime(request_time)
            elif not isinstance(request_time, datetime):
                request_time = pd.to_datetime(request_time)

            response_time = None
            if 'response_time' in row and pd.notna(row.get('response_time')):
                response_time = row['response_time']
                if isinstance(response_time, str):
                    response_time = pd.to_datetime(response_time)
                elif not isinstance(response_time, datetime):
                    response_time = pd.to_datetime(response_time)

            records.append(Consultation(
                consultation_id=str(row['consultation_id']),
                requester_dept=str(row['requester_dept']),
                target_dept=str(row['target_dept']),
                request_time=request_time,
                accepted=bool(row['accepted']),
                response_time=response_time
            ))

        return records


def load_all_data(
    transfer_file: Optional[str] = None,
    consultation_file: Optional[str] = None,
    data_dir: Optional[str] = None
) -> Tuple[list[TransferRecord], list[Consultation]]:
    """便捷函数：加载所有数据.

    Args:
        transfer_file: 转科记录文件路径
        consultation_file: 会诊记录文件路径
        data_dir: 数据目录（如果文件名为相对路径）

    Returns:
        (transfer_records, consultations) 元组
    """
    transfers = []
    consultations = []

    if data_dir:
        data_path = Path(data_dir)
    else:
        data_path = Path('.')

    if transfer_file:
        transfer_path = Path(transfer_file)
        if not transfer_path.is_absolute():
            transfer_path = data_path / transfer_path
        loader = TransferRecordLoader(str(transfer_path))
        transfers = loader.load_records()

    if consultation_file:
        consultation_path = Path(consultation_file)
        if not consultation_path.is_absolute():
            consultation_path = data_path / consultation_path
        loader = ConsultationLoader(str(consultation_path))
        consultations = loader.load_records()

    return transfers, consultations
