"""LLM归因分析模块.

调用LLM API生成科室"领地保护"行为归因报告和辩护分析。
支持OpenAI/Claude/本地模型，提供流式输出供CLI实时显示。
"""

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Optional, Callable, Iterator, Any
from datetime import datetime

from .config import ConfigManager


# 检查可用的 LLM 库
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


def _convert_barrier_report(barrier_report) -> dict:
    """将BarrierReport对象或字典转换为字典格式.

    Args:
        barrier_report: BarrierReport对象或字典

    Returns:
        dict格式的壁垒报告
    """
    if barrier_report is None:
        return {"one_way_barriers": [], "transfer_delays": [], "referral_loops": []}
    if isinstance(barrier_report, dict):
        return barrier_report
    # 如果是BarrierReport对象，手动转换
    return {
        "one_way_barriers": barrier_report.one_way_barriers if hasattr(barrier_report, 'one_way_barriers') else [],
        "transfer_delays": barrier_report.transfer_delays if hasattr(barrier_report, 'transfer_delays') else [],
        "referral_loops": barrier_report.referral_loops if hasattr(barrier_report, 'referral_loops') else []
    }


@dataclass
class LLMAnalysisResult:
    """LLM分析结果."""
    accusation_report: str = ""  # 指控方报告（领地保护证据链）
    defense_report: str = ""      # 辩护方报告（合理留院理由）
    balanced_analysis: str = ""    # 平衡视角分析
    department_id: str = ""       # 科室ID
    department_name: str = ""      # 科室名称
    territory_index: float = 0.0   # 领地保护指数
    generated_at: str = ""         # 生成时间
    model_used: str = ""           # 使用的模型

    def to_dict(self) -> dict:
        return {
            "department_id": self.department_id,
            "department_name": self.department_name,
            "territory_index": round(self.territory_index, 3),
            "accusation_report": self.accusation_report,
            "defense_report": self.defense_report,
            "balanced_analysis": self.balanced_analysis,
            "generated_at": self.generated_at,
            "model_used": self.model_used
        }


@dataclass
class BatchLLMAnalysisResult:
    """批量LLM分析结果."""
    results: list = field(default_factory=list)  # list of LLMAnalysisResult
    total_departments: int = 0
    successful: int = 0
    failed: int = 0
    generated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "total_departments": self.total_departments,
            "successful": self.successful,
            "failed": self.failed,
            "generated_at": self.generated_at,
            "results": [r.to_dict() for r in self.results]
        }


class LLMAnalyzer:
    """LLM归因分析器."""

    def __init__(self, config: Optional[ConfigManager] = None):
        """初始化LLM分析器.

        Args:
            config: 配置管理器实例
        """
        self.config = config or ConfigManager()
        self.llm_config = self.config.llm
        self.provider = self.llm_config.get("provider", "openai")
        self.model = self.llm_config.get("model", "gpt-4")
        self.temperature = self.llm_config.get("temperature", 0.7)
        self.max_tokens = self.llm_config.get("max_tokens", 2000)
        self.api_base = self.llm_config.get("api_base")

        self._client = None
        self._init_client()

    def _init_client(self) -> None:
        """初始化LLM客户端."""
        api_key = self.llm_config.get("api_key") or os.getenv("LLM_API_KEY")

        if not api_key:
            print("警告: 未设置 LLM_API_KEY，将使用模拟输出", file=sys.stderr)
            self._client = None
            return

        if self.provider == "openai":
            if not OPENAI_AVAILABLE:
                print("警告: OpenAI库未安装，将使用模拟输出", file=sys.stderr)
                self._client = None
                return
            self._client = OpenAI(api_key=api_key, base_url=self.api_base)
        elif self.provider == "anthropic":
            if not ANTHROPIC_AVAILABLE:
                print("警告: Anthropic库未安装，将使用模拟输出", file=sys.stderr)
                self._client = None
                return
            self._client = anthropic.Anthropic(api_key=api_key)
        elif self.provider == "local" or self.api_base:
            # 本地模型或自定义API（如vLLM、Ollama等）
            if OPENAI_AVAILABLE:
                self._client = OpenAI(api_key=api_key or "dummy", base_url=self.api_base or "http://localhost:8000/v1")
            else:
                print("警告: OpenAI库未安装，将使用模拟输出", file=sys.stderr)
                self._client = None
        else:
            print(f"警告: 未知的LLM提供商 '{self.provider}'，将使用模拟输出", file=sys.stderr)
            self._client = None

    def _build_accusation_prompt(self, dept_data: dict, territory_result: dict) -> str:
        """构建指控方报告的prompt.

        Args:
            dept_data: 科室相关数据（壁垒报告、会诊分析、LOS分析等）
            territory_result: 领地保护指数结果

        Returns:
            prompt字符串
        """
        dept_name = dept_data.get("dept_name", "未知科室")
        dept_id = dept_data.get("dept_id", "")
        overall_score = dept_data.get("overall_score", 0.0)
        barrier_score = dept_data.get("barrier_score", 0.0)
        rejection_score = dept_data.get("rejection_score", 0.0)
        los_score = dept_data.get("los_score", 0.0)

        # 提取壁垒详情
        barriers = dept_data.get("barriers", [])
        consultation_rejection_rate = dept_data.get("consultation_rejection_rate", 0.0)
        avg_los = dept_data.get("avg_los", 0.0)
        avg_los_zscore = dept_data.get("avg_los_zscore", 0.0)

        prompt = f"""你是一位医院管理专家，负责分析科室间患者流转障碍问题。

请对以下科室的"领地保护"嫌疑进行指控性分析（为医务科提供决策参考）：

【科室信息】
- 科室名称: {dept_name}
- 科室ID: {dept_id}
- 综合领地保护指数: {overall_score:.3f}（0-1，越高表示"领地保护"嫌疑越大）
  - 壁垒得分: {barrier_score:.3f}
  - 会诊拒绝得分: {rejection_score:.3f}
  - 留院时间得分: {los_score:.3f}

【具体数据】
- 会诊拒绝率: {consultation_rejection_rate:.1%}
- 平均住院日: {avg_los:.1f}天
- 住院日Z-score: {avg_los_zscore:.2f}
- 壁垒类型: {', '.join(barriers) if barriers else '无明显壁垒'}

请撰写一份指控性分析报告，需要：
1. 列举该科室在患者流转方面的可疑行为模式
2. 分析可能的原因（资源竞争、绩效考量、管理便利等）
3. 引用具体数据作为"证据"
4. 提出需要该科室回应的具体问题

要求：使用中性、专业的语言，基于数据说话，不要过度推测。报告长度300-500字。
"""
        return prompt

    def _build_defense_prompt(self, dept_data: dict, territory_result: dict) -> str:
        """构建辩护方报告的prompt.

        Args:
            dept_data: 科室相关数据
            territory_result: 领地保护指数结果

        Returns:
            prompt字符串
        """
        dept_name = dept_data.get("dept_name", "未知科室")
        dept_id = dept_data.get("dept_id", "")
        overall_score = dept_data.get("overall_score", 0.0)
        barrier_score = dept_data.get("barrier_score", 0.0)
        rejection_score = dept_data.get("rejection_score", 0.0)
        los_score = dept_data.get("los_score", 0.0)

        barriers = dept_data.get("barriers", [])
        consultation_rejection_rate = dept_data.get("consultation_rejection_rate", 0.0)
        avg_los = dept_data.get("avg_los", 0.0)
        avg_los_zscore = dept_data.get("avg_los_zscore", 0.0)
        transfer_in = dept_data.get("transfer_in", 0)
        transfer_out = dept_data.get("transfer_out", 0)

        prompt = f"""你是一位科室管理者，负责为科室在患者流转方面的行为进行合理解释。

请对以下科室的流转数据进行辩护性分析：

【科室信息】
- 科室名称: {dept_name}
- 科室ID: {dept_id}
- 综合领地保护指数: {overall_score:.3f}
  - 壁垒得分: {barrier_score:.3f}
  - 会诊拒绝得分: {rejection_score:.3f}
  - 留院时间得分: {los_score:.3f}

【具体数据】
- 会诊拒绝率: {consultation_rejection_rate:.1%}
- 转入患者数: {transfer_in}
- 转出患者数: {transfer_out}
- 平均住院日: {avg_los:.1f}天
- 住院日Z-score: {avg_los_zscore:.2f}
- 壁垒标记: {', '.join(barriers) if barriers else '无明显壁垒'}

请撰写一份辩护性分析报告，需要：
1. 解释这些数据背后可能的合理原因（如收治疑难重症、专科特点、ICU周转等）
2. 指出数据指标的局限性（如未考虑病种复杂度、未区分急诊/平诊等）
3. 说明科室在患者流转方面的积极举措
4. 提出改进建议而非防御性辩解

要求：使用中性、专业的语言，既要有理有据，也要承认不足。报告长度300-500字。
"""
        return prompt

    def _build_balanced_prompt(self, dept_data: dict, territory_result: dict) -> str:
        """构建平衡视角分析的prompt.

        Args:
            dept_data: 科室相关数据
            territory_result: 领地保护指数结果

        Returns:
            prompt字符串
        """
        dept_name = dept_data.get("dept_name", "未知科室")
        dept_id = dept_data.get("dept_id", "")
        overall_score = dept_data.get("overall_score", 0.0)

        barriers = dept_data.get("barriers", [])
        consultation_rejection_rate = dept_data.get("consultation_rejection_rate", 0.0)
        avg_los = dept_data.get("avg_los", 0.0)
        transfer_in = dept_data.get("transfer_in", 0)
        transfer_out = dept_data.get("transfer_out", 0)

        prompt = f"""你是一位中立的医院管理顾问，负责对科室流转数据进行客观分析。

请对以下科室的患者流转情况进行平衡性分析：

【科室信息】
- 科室名称: {dept_name}
- 科室ID: {dept_id}
- 综合领地保护指数: {overall_score:.3f}（0-1，越高表示流转障碍越明显）

【核心数据】
- 会诊拒绝率: {consultation_rejection_rate:.1%}
- 转入/转出比: {transfer_in}/{transfer_out}
- 平均住院日: {avg_los:.1f}天
- 壁垒标记: {', '.join(barriers) if barriers else '无明显壁垒'}

请撰写一份平衡视角的分析报告，需要：
1. 客观描述该科室的流转特点和模式
2. 区分"真正的壁垒"和"统计假象"
3. 考虑科室专科特点、病种结构等客观因素
4. 提出切实可行的改进建议
5. 评估问题的重要性和优先级

要求：使用中性、专业的语言，力求客观公正。报告长度400-600字。
"""
        return prompt

    def _call_llm_stream(self, prompt: str) -> Iterator[str]:
        """调用LLM API并返回流式输出.

        Args:
            prompt: 输入prompt

        Yields:
            生成的文本片段
        """
        if not self._client:
            # 模拟流式输出
            import time
            words = ["[模拟输出] ", "由于未配置LLM API密钥，", "这是模拟的LLM分析输出。", "请配置OPENAI_API_KEY或ANTHROPIC_API_KEY后重试。"]
            for word in words:
                yield word
                time.sleep(0.05)
            return

        try:
            if self.provider == "openai" or self.api_base:
                response = self._client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    stream=True
                )
                for chunk in response:
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content

            elif self.provider == "anthropic":
                response = self._client.messages.stream(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    messages=[{"role": "user", "content": prompt}]
                )
                with response as stream:
                    for text in stream.text_stream:
                        yield text

        except Exception as e:
            yield f"\n[错误] LLM API调用失败: {str(e)}"
            # 回退到模拟输出
            import time
            words = ["[降级输出] ", "由于API调用失败，", "这是降级的模拟分析输出。", f"错误信息: {str(e)}"]
            for word in words:
                yield word
                time.sleep(0.05)

    def _call_llm(self, prompt: str) -> str:
        """调用LLM API（非流式）.

        Args:
            prompt: 输入prompt

        Returns:
            生成的完整文本
        """
        if not self._client:
            return f"[模拟输出] 由于未配置LLM_API_KEY，这是模拟的LLM分析输出。请配置API密钥后重试。"

        try:
            if self.provider == "openai" or self.api_base:
                response = self._client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.temperature,
                    max_tokens=self.max_tokens
                )
                return response.choices[0].message.content

            elif self.provider == "anthropic":
                response = self._client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    messages=[{"role": "user", "content": prompt}]
                )
                return response.content[0].text

        except Exception as e:
            return f"[错误] LLM API调用失败: {str(e)}\n\n[降级输出] 由于API调用失败，返回降级模拟分析。"

    def generate_accusation_report(
        self,
        dept_data: dict,
        territory_result: dict,
        stream_callback: Optional[Callable[[str], None]] = None
    ) -> str:
        """生成指控方报告（领地保护证据链）.

        Args:
            dept_data: 科室相关数据
            territory_result: 领地保护指数结果
            stream_callback: 流式输出回调函数

        Returns:
            指控报告文本
        """
        prompt = self._build_accusation_prompt(dept_data, territory_result)

        if stream_callback:
            full_text = ""
            for chunk in self._call_llm_stream(prompt):
                full_text += chunk
                stream_callback(chunk)
            return full_text
        else:
            return self._call_llm(prompt)

    def generate_defense_report(
        self,
        dept_data: dict,
        territory_result: dict,
        stream_callback: Optional[Callable[[str], None]] = None
    ) -> str:
        """生成辩护方报告（合理留院理由）.

        Args:
            dept_data: 科室相关数据
            territory_result: 领地保护指数结果
            stream_callback: 流式输出回调函数

        Returns:
            辩护报告文本
        """
        prompt = self._build_defense_prompt(dept_data, territory_result)

        if stream_callback:
            full_text = ""
            for chunk in self._call_llm_stream(prompt):
                full_text += chunk
                stream_callback(chunk)
            return full_text
        else:
            return self._call_llm(prompt)

    def generate_balanced_analysis(
        self,
        dept_data: dict,
        territory_result: dict,
        stream_callback: Optional[Callable[[str], None]] = None
    ) -> str:
        """生成平衡视角的LLM分析.

        Args:
            dept_data: 科室相关数据
            territory_result: 领地保护指数结果
            stream_callback: 流式输出回调函数

        Returns:
            平衡分析文本
        """
        prompt = self._build_balanced_prompt(dept_data, territory_result)

        if stream_callback:
            full_text = ""
            for chunk in self._call_llm_stream(prompt):
                full_text += chunk
                stream_callback(chunk)
            return full_text
        else:
            return self._call_llm(prompt)

    def analyze_department(
        self,
        dept_data: dict,
        territory_result: dict,
        include_all_views: bool = True,
        stream_callback: Optional[Callable[[str], None]] = None
    ) -> LLMAnalysisResult:
        """对单个科室进行LLM分析.

        Args:
            dept_data: 科室相关数据
            territory_result: 领地保护指数结果
            include_all_views: 是否包含指控/辩护/平衡三种视角
            stream_callback: 流式输出回调函数

        Returns:
            LLMAnalysisResult分析结果
        """
        result = LLMAnalysisResult(
            department_id=dept_data.get("dept_id", ""),
            department_name=dept_data.get("dept_name", "未知科室"),
            territory_index=dept_data.get("overall_score", 0.0),
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            model_used=f"{self.provider}/{self.model}" if self._client else "mock"
        )

        if include_all_views:
            if stream_callback:
                stream_callback(f"\n【{result.department_name}】LLM分析中...\n")

            result.accusation_report = self.generate_accusation_report(
                dept_data, territory_result, stream_callback
            )
            result.defense_report = self.generate_defense_report(
                dept_data, territory_result, stream_callback
            )
            result.balanced_analysis = self.generate_balanced_analysis(
                dept_data, territory_result, stream_callback
            )
        else:
            # 只生成平衡分析
            result.balanced_analysis = self.generate_balanced_analysis(
                dept_data, territory_result, stream_callback
            )

        return result

    def analyze_all_departments(
        self,
        territory_result: dict,
        consultation_result: Optional[dict] = None,
        barrier_report: Optional[dict] = None,
        los_result: Optional[dict] = None,
        high_risk_only: bool = False,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> BatchLLMAnalysisResult:
        """批量分析所有科室.

        Args:
            territory_result: 领地保护指数结果
            consultation_result: 会诊分析结果（可选）
            barrier_report: 壁垒检测报告（可选）
            los_result: 留院时间分析结果（可选）
            high_risk_only: 是否只分析高风险科室
            progress_callback: 进度回调函数 (current, total, dept_name)

        Returns:
            BatchLLMAnalysisResult批量结果
        """
        batch_result = BatchLLMAnalysisResult(
            total_departments=len(territory_result.get("territory_indices", [])),
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

        territories = territory_result.get("territory_indices", [])

        for idx, ti in enumerate(territories):
            if high_risk_only and ti.get("overall_score", 0) <= 0.6:
                continue

            dept_data = {
                "dept_id": ti.get("dept_id", ""),
                "dept_name": ti.get("dept_name", "未知科室"),
                "overall_score": ti.get("overall_score", 0.0),
                "barrier_score": ti.get("barrier_score", 0.0),
                "rejection_score": ti.get("rejection_score", 0.0),
                "los_score": ti.get("los_score", 0.0),
                "barriers": [],
                "consultation_rejection_rate": 0.0,
                "avg_los": 0.0,
                "avg_los_zscore": 0.0,
                "transfer_in": 0,
                "transfer_out": 0
            }

            # 补充会诊数据
            if consultation_result:
                dept_stats = consultation_result.get("department_stats", {})
                if dept_data["dept_id"] in dept_stats:
                    stats = dept_stats[dept_data["dept_id"]]
                    dept_data["consultation_rejection_rate"] = stats.get("rejection_rate", 0.0)

            # 补充壁垒数据
            if barrier_report:
                barrier_dict = _convert_barrier_report(barrier_report)
                for barrier in barrier_dict.get("one_way_barriers", []):
                    if barrier.get("dept_id") == dept_data["dept_id"]:
                        dept_data["barriers"].append(barrier.get("barrier_type", "unknown"))

            # 补充LOS数据
            if los_result:
                dept_los = los_result.get("department_los", {})
                if dept_data["dept_id"] in dept_los:
                    dept_data["avg_los"] = dept_los[dept_data["dept_id"]].get("avg_los", 0.0)
                    dept_data["avg_los_zscore"] = dept_los[dept_data["dept_id"]].get("z_score", 0.0)

            if progress_callback:
                progress_callback(idx + 1, batch_result.total_departments, dept_data["dept_name"])

            try:
                result = self.analyze_department(dept_data, territory_result, include_all_views=True)
                batch_result.results.append(result)
                batch_result.successful += 1
            except Exception as e:
                batch_result.failed += 1
                print(f"警告: 分析科室 {dept_data['dept_name']} 失败: {str(e)}", file=sys.stderr)

        return batch_result


def format_llm_report(result: LLMAnalysisResult, include_all_views: bool = True) -> str:
    """格式化LLM分析报告（供CLI输出）.

    Args:
        result: LLMAnalysisResult分析结果
        include_all_views: 是否包含指控/辩护/平衡三种视角

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("\n" + "=" * 70)
    lines.append(f"LLM归因分析报告 - {result.department_name}")
    lines.append("=" * 70)
    lines.append(f"科室ID: {result.department_id}")
    lines.append(f"领地保护指数: {result.territory_index:.3f}")
    lines.append(f"分析时间: {result.generated_at}")
    lines.append(f"使用模型: {result.model_used}")

    if include_all_views:
        lines.append("\n" + "-" * 70)
        lines.append("【指控方报告 - 领地保护证据链】")
        lines.append("-" * 70)
        lines.append(result.accusation_report)

        lines.append("\n" + "-" * 70)
        lines.append("【辩护方报告 - 合理留院理由】")
        lines.append("-" * 70)
        lines.append(result.defense_report)

        lines.append("\n" + "-" * 70)
        lines.append("【平衡视角分析】")
        lines.append("-" * 70)
        lines.append(result.balanced_analysis)
    else:
        lines.append("\n" + "-" * 70)
        lines.append("【分析报告】")
        lines.append("-" * 70)
        lines.append(result.balanced_analysis)

    lines.append("=" * 70)

    return "\n".join(lines)


def format_batch_llm_report(batch_result: BatchLLMAnalysisResult) -> str:
    """格式化批量LLM分析报告（供CLI输出）.

    Args:
        batch_result: BatchLLMAnalysisResult批量结果

    Returns:
        格式化的报告字符串
    """
    lines = []
    lines.append("\n" + "=" * 70)
    lines.append("LLM归因分析批量报告")
    lines.append("=" * 70)
    lines.append(f"总科室数: {batch_result.total_departments}")
    lines.append(f"成功分析: {batch_result.successful}")
    lines.append(f"失败: {batch_result.failed}")
    lines.append(f"生成时间: {batch_result.generated_at}")

    for result in batch_result.results:
        lines.append(format_llm_report(result, include_all_views=True))

    return "\n".join(lines)


if __name__ == "__main__":
    # 测试代码
    print("LLM归因分析模块测试")
    print("-" * 40)

    # 创建分析器（会使用模拟输出因为没有API密钥）
    analyzer = LLMAnalyzer()

    # 测试数据
    test_dept_data = {
        "dept_id": "D001",
        "dept_name": "心内科",
        "overall_score": 0.653,
        "barrier_score": 0.6,
        "rejection_score": 0.75,
        "los_score": 0.55,
        "barriers": ["dominant_out"],
        "consultation_rejection_rate": 0.45,
        "avg_los": 16.5,
        "avg_los_zscore": 1.28,
        "transfer_in": 15,
        "transfer_out": 42
    }

    test_territory_result = {
        "territory_indices": [
            {"dept_id": "D001", "dept_name": "心内科", "overall_score": 0.653}
        ]
    }

    # 测试流式输出
    print("\n测试指控报告生成（流式）:")
    print("-" * 40)

    def stream_callback(chunk: str):
        print(chunk, end="", flush=True)

    result = analyzer.analyze_department(
        test_dept_data,
        test_territory_result,
        include_all_views=True,
        stream_callback=stream_callback
    )

    print("\n\n" + format_llm_report(result))

    print("\n测试完成")
