"""Configuration manager for patient transfer territory detector."""

import os
from pathlib import Path
from typing import Any, Optional
import yaml
from dotenv import load_dotenv


class ConfigManager:
    """配置管理器."""

    DEFAULT_CONFIG = {
        "thresholds": {
            "consultation_rejection_rate": 0.3,
            "avg_los_outlier_zscore": 2.0,
            "barrier_sensitivity": 0.5,
            "transfer_delay_hours": 72  # 超过72小时视为延迟
        },
        "weights": {
            "rejection_score": 0.4,
            "barrier_score": 0.3,
            "los_score": 0.3
        },
        "llm": {
            "provider": "openai",
            "model": "gpt-4",
            "temperature": 0.7,
            "max_tokens": 2000,
            "api_base": None  # 用于配置代理或本地模型
        },
        "output": {
            "format": "json",
            "include_raw_data": False,
            "verbose": True
        }
    }

    def __init__(self, config_path: Optional[str] = None):
        """初始化配置管理器.

        Args:
            config_path: 配置文件路径（YAML格式）
        """
        self.config_path = config_path
        self._config = self.DEFAULT_CONFIG.copy()

        # 加载 .env 文件
        load_dotenv()

        # 如果提供了配置文件，加载并合并
        if config_path:
            self.load_from_file(config_path)

        # 从环境变量覆盖配置
        self._load_from_env()

    def load_from_file(self, config_path: str) -> None:
        """从 YAML 文件加载配置."""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        with open(path, 'r', encoding='utf-8') as f:
            user_config = yaml.safe_load(f)

        if user_config:
            self._deep_update(self._config, user_config)

    def _load_from_env(self) -> None:
        """从环境变量加载配置."""
        # LLM 配置
        if api_key := os.getenv('LLM_API_KEY'):
            self._config.setdefault('llm', {})['api_key'] = api_key

        if provider := os.getenv('LLM_PROVIDER'):
            self._config['llm']['provider'] = provider

        if model := os.getenv('LLM_MODEL'):
            self._config['llm']['model'] = model

        if api_base := os.getenv('LLM_API_BASE'):
            self._config['llm']['api_base'] = api_base

        # 阈值配置
        if rejection_rate := os.getenv('THRESHOLD_REJECTION_RATE'):
            self._config['thresholds']['consultation_rejection_rate'] = float(rejection_rate)

        if los_zscore := os.getenv('THRESHOLD_LOS_ZSCORE'):
            self._config['thresholds']['avg_los_outlier_zscore'] = float(los_zscore)

        if barrier_sens := os.getenv('THRESHOLD_BARRIER_SENSITIVITY'):
            self._config['thresholds']['barrier_sensitivity'] = float(barrier_sens)

        # 权重配置
        if rej_weight := os.getenv('WEIGHT_REJECTION'):
            self._config['weights']['rejection_score'] = float(rej_weight)

        if barrier_weight := os.getenv('WEIGHT_BARRIER'):
            self._config['weights']['barrier_score'] = float(barrier_weight)

        if los_weight := os.getenv('WEIGHT_LOS'):
            self._config['weights']['los_score'] = float(los_weight)

    def _deep_update(self, base: dict, update: dict) -> None:
        """深度更新字典."""
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_update(base[key], value)
            else:
                base[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值，支持点号分隔的路径（如 'thresholds.consultation_rejection_rate'）."""
        keys = key.split('.')
        value = self._config

        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default

        return value

    @property
    def thresholds(self) -> dict:
        """获取阈值配置."""
        return self._config.get('thresholds', {})

    # ========== 阈值便捷访问方法 ==========

    def get_consultation_rejection_threshold(self) -> float:
        """获取会诊拒绝率阈值."""
        return self.get('thresholds.consultation_rejection_rate', 0.3)

    def get_los_zscore_threshold(self) -> float:
        """获取留院时间Z-score阈值."""
        return self.get('thresholds.avg_los_outlier_zscore', 2.0)

    def get_los_iqr_multiplier(self) -> float:
        """获取留院时间IQR倍数阈值."""
        return self.get('thresholds.los_iqr_multiplier', 1.5)

    def get_los_outlier_method(self) -> str:
        """获取留院时间异常检测方法."""
        return self.get('thresholds.los_outlier_method', 'iqr')

    def get_barrier_sensitivity(self) -> float:
        """获取壁垒检测灵敏度."""
        return self.get('thresholds.barrier_sensitivity', 0.5)

    def get_transfer_delay_hours(self) -> float:
        """获取转科延迟阈值（小时）."""
        return self.get('thresholds.transfer_delay_hours', 72)

    def get_transfer_balance_ratio(self) -> float:
        """获取转入转出平衡比例阈值."""
        return self.get('thresholds.transfer_balance_ratio', 0.2)

    def get_consultation_min_samples(self) -> int:
        """获取会诊最小样本数."""
        return self.get('thresholds.consultation_min_samples', 5)

    def get_referral_loop_min_length(self) -> int:
        """获取循环转科最小循环长度."""
        return self.get('thresholds.referral_loop_min_length', 3)

    def get_referral_loop_min_count(self) -> int:
        """获取循环转科最小循环次数."""
        return self.get('thresholds.referral_loop_min_count', 2)

    # ========== 权重便捷访问方法 ==========

    def get_weight_rejection(self) -> float:
        """获取会诊拒绝率权重."""
        return self.get('weights.rejection_score', 0.4)

    def get_weight_barrier(self) -> float:
        """获取壁垒得分权重."""
        return self.get('weights.barrier_score', 0.3)

    def get_weight_los(self) -> float:
        """获取留院时间权重."""
        return self.get('weights.los_score', 0.3)

    # ========== 规则引擎配置 ==========

    def is_rules_enabled(self) -> bool:
        """是否启用规则引擎."""
        return self.get('rules.enabled', True)

    def get_rule_priority(self, level: str) -> list:
        """获取指定优先级的规则列表.

        Args:
            level: "critical", "high", "medium", "low"

        Returns:
            规则列表
        """
        return self.get(f'rules.priority.{level}', [])

    # ========== 配置验证 ==========

    def validate_thresholds(self) -> tuple[bool, list]:
        """验证阈值配置的合法性.

        Returns:
            (是否有效, 错误信息列表)
        """
        errors = []

        # 验证会诊拒绝率
        rej_rate = self.get_consultation_rejection_threshold()
        if not 0 <= rej_rate <= 1:
            errors.append(f"会诊拒绝率阈值必须在[0,1]范围内，当前值: {rej_rate}")

        # 验证权重
        total_weight = (
            self.get_weight_rejection() +
            self.get_weight_barrier() +
            self.get_weight_los()
        )
        if abs(total_weight - 1.0) > 0.01:
            errors.append(f"权重总和必须为1.0，当前值: {total_weight}")

        # 验证LOS异常检测方法
        method = self.get_los_outlier_method()
        if method not in ('iqr', 'zscore'):
            errors.append(f"LOS异常检测方法必须是'iqr'或'zscore'，当前值: {method}")

        # 验证壁垒灵敏度
        sens = self.get_barrier_sensitivity()
        if not 0 <= sens <= 1:
            errors.append(f"壁垒检测灵敏度必须在[0,1]范围内，当前值: {sens}")

        return len(errors) == 0, errors

    @property
    def weights(self) -> dict:
        """获取权重配置."""
        return self._config.get('weights', {})

    @property
    def llm(self) -> dict:
        """获取 LLM 配置."""
        return self._config.get('llm', {})

    @property
    def output(self) -> dict:
        """获取输出配置."""
        return self._config.get('output', {})

    def to_dict(self) -> dict:
        """返回完整配置字典."""
        return self._config.copy()

    def save(self, output_path: Optional[str] = None) -> None:
        """保存配置到文件."""
        path = output_path or self.config_path
        if not path:
            raise ValueError("未指定输出路径")

        with open(path, 'w', encoding='utf-8') as f:
            yaml.dump(self._config, f, allow_unicode=True, default_flow_style=False)


def load_config(config_path: Optional[str] = None) -> ConfigManager:
    """便捷函数：加载配置.

    Args:
        config_path: 配置文件路径

    Returns:
        ConfigManager 实例
    """
    return ConfigManager(config_path)
