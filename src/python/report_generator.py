"""HTML Report Generator for Patient Transfer Territory Analysis.

生成独立的HTML可视化报告，包含：
- D3.js 流转拓扑图（力导向图）
- 科室排名表格
- 壁垒告警列表
- 完整的分析摘要
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import (
    TransferRecord,
    Consultation,
    DepartmentStats,
    TransferGraph,
    BarrierReport,
    TerritoryIndex,
    AnalysisResult,
)


@dataclass
class ReportMetadata:
    """报告元数据."""
    title: str = "患者流转\"领地保护\"行为分析报告"
    generated_at: str = ""
    data_period: str = ""
    department_count: int = 0
    transfer_count: int = 0
    consultation_count: int = 0
    version: str = "1.0.0"


class HTMLReportGenerator:
    """HTML报告生成器."""

    def __init__(self, template_path: Optional[str] = None):
        """初始化报告生成器.

        Args:
            template_path: HTML模板文件路径
        """
        if template_path is None:
            # 默认模板路径
            template_path = Path(__file__).parent.parent.parent / "templates" / "report.html"

        self.template_path = Path(template_path)
        self.template_content = None

    def _load_template(self) -> str:
        """加载HTML模板."""
        if self.template_content is None:
            if self.template_path.exists():
                self.template_content = self.template_path.read_text(encoding="utf-8")
            else:
                # 如果模板不存在，使用内置模板
                self.template_content = self._get_default_template()
        return self.template_content

    def _get_default_template(self) -> str:
        """获取默认的内置HTML模板."""
        return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{TITLE}}</title>
    <script src="https://d3js.org/d3.v7.min.js"></script>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: #f5f7fa;
            color: #333;
            line-height: 1.6;
        }
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }
        header {
            background: linear-gradient(135deg, #1a73e8 0%, #0d47a1 100%);
            color: white;
            padding: 30px 20px;
            margin-bottom: 30px;
            border-radius: 8px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }
        header h1 {
            font-size: 1.8em;
            margin-bottom: 10px;
        }
        header .meta {
            font-size: 0.9em;
            opacity: 0.9;
        }
        .summary-cards {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        .card {
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .card h3 {
            font-size: 0.9em;
            color: #666;
            text-transform: uppercase;
            margin-bottom: 8px;
        }
        .card .value {
            font-size: 2em;
            font-weight: bold;
            color: #1a73e8;
        }
        .card.alert .value {
            color: #d32f2f;
        }
        .card.warning .value {
            color: #f57c00;
        }
        .section {
            background: white;
            padding: 25px;
            margin-bottom: 25px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .section h2 {
            font-size: 1.3em;
            color: #1a73e8;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #e0e0e0;
        }
        #graph-container {
            width: 100%;
            height: 500px;
            background: #fafafa;
            border-radius: 8px;
            border: 1px solid #e0e0e0;
            overflow: hidden;
        }
        .node {
            cursor: pointer;
        }
        .node circle {
            stroke: #fff;
            stroke-width: 2px;
        }
        .node text {
            font-size: 10px;
            fill: #333;
            pointer-events: none;
        }
        .link {
            stroke: #999;
            stroke-opacity: 0.6;
        }
        .link.highlighted {
            stroke: #1a73e8;
            stroke-opacity: 1;
            stroke-width: 3px;
        }
        .risk-high { fill: #d32f2f; }
        .risk-medium { fill: #f57c00; }
        .risk-low { fill: #388e3c; }
        table {
            width: 100%;
            border-collapse: collapse;
        }
        th, td {
            padding: 12px 8px;
            text-align: left;
            border-bottom: 1px solid #e0e0e0;
        }
        th {
            background: #f5f7fa;
            font-weight: 600;
            color: #555;
        }
        tr:hover {
            background: #fafafa;
        }
        .badge {
            display: inline-block;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 0.8em;
            font-weight: 600;
        }
        .badge-high {
            background: #ffebee;
            color: #c62828;
        }
        .badge-medium {
            background: #fff3e0;
            color: #ef6c00;
        }
        .badge-low {
            background: #e8f5e9;
            color: #2e7d32;
        }
        .alert-list {
            list-style: none;
        }
        .alert-item {
            padding: 12px 15px;
            margin-bottom: 10px;
            border-radius: 6px;
            border-left: 4px solid;
        }
        .alert-item.critical {
            background: #ffebee;
            border-color: #d32f2f;
        }
        .alert-item.warning {
            background: #fff3e0;
            border-color: #f57c00;
        }
        .alert-item.info {
            background: #e3f2fd;
            border-color: #1976d2;
        }
        .alert-item strong {
            color: inherit;
        }
        .tooltip {
            position: absolute;
            background: rgba(0,0,0,0.8);
            color: white;
            padding: 10px;
            border-radius: 6px;
            font-size: 0.85em;
            pointer-events: none;
            z-index: 1000;
            max-width: 250px;
        }
        .legend {
            display: flex;
            justify-content: center;
            gap: 25px;
            margin-top: 15px;
        }
        .legend-item {
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 0.9em;
        }
        .legend-color {
            width: 14px;
            height: 14px;
            border-radius: 50%;
        }
        footer {
            text-align: center;
            padding: 20px;
            color: #888;
            font-size: 0.85em;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>{{TITLE}}</h1>
            <div class="meta">
                <div>生成时间: {{GENERATED_AT}}</div>
                <div>数据范围: {{DATA_PERIOD}}</div>
            </div>
        </header>

        <div class="summary-cards">
            <div class="card">
                <h3>分析科室数</h3>
                <div class="value">{{DEPT_COUNT}}</div>
            </div>
            <div class="card">
                <h3>转科记录数</h3>
                <div class="value">{{TRANSFER_COUNT}}</div>
            </div>
            <div class="card">
                <h3>会诊记录数</h3>
                <div class="value">{{CONSULTATION_COUNT}}</div>
            </div>
            <div class="card alert">
                <h3>高风险科室</h3>
                <div class="value">{{HIGH_RISK_COUNT}}</div>
            </div>
            <div class="card warning">
                <h3>中风险科室</h3>
                <div class="value">{{MEDIUM_RISK_COUNT}}</div>
            </div>
        </div>

        <div class="section">
            <h2>流转拓扑图</h2>
            <div id="graph-container"></div>
            <div class="legend">
                <div class="legend-item">
                    <div class="legend-color" style="background: #d32f2f;"></div>
                    <span>高风险 (领地保护倾向)</span>
                </div>
                <div class="legend-item">
                    <div class="legend-color" style="background: #f57c00;"></div>
                    <span>中风险</span>
                </div>
                <div class="legend-item">
                    <div class="legend-color" style="background: #388e3c;"></div>
                    <span>低风险</span>
                </div>
            </div>
        </div>

        <div class="section">
            <h2>科室排名 (按领地保护程度)</h2>
            <table>
                <thead>
                    <tr>
                        <th>排名</th>
                        <th>科室</th>
                        <th>综合指数</th>
                        <th>壁垒得分</th>
                        <th>拒绝得分</th>
                        <th>留院得分</th>
                        <th>风险等级</th>
                    </tr>
                </thead>
                <tbody>
                    {{TERRITORY_TABLE_ROWS}}
                </tbody>
            </table>
        </div>

        <div class="section">
            <h2>壁垒告警</h2>
            {{#if BARRIERS_EXIST}}
            <ul class="alert-list">
                {{BARRIER_ALERTS}}
            </ul>
            {{else}}
            <p style="color: #666; text-align: center; padding: 20px;">
                未检测到明显的流转壁垒
            </p>
            {{/if}}
        </div>

        <footer>
            <p>患者流转"领地保护"行为检测器 v{{VERSION}}</p>
            <p>Generated by Patient Transfer Territory Detector</p>
        </footer>
    </div>

    <div id="tooltip" class="tooltip" style="display: none;"></div>

    <script>
        // 图数据
        const graphData = {{GRAPH_JSON}};

        // 领地指数数据
        const territoryData = {{TERRITORY_JSON}};

        // 创建节点映射
        const nodeMap = new Map();
        graphData.nodes.forEach(n => nodeMap.set(n.id, n));

        // 设置SVG
        const container = document.getElementById('graph-container');
        const width = container.clientWidth;
        const height = container.clientHeight;

        const svg = d3.select('#graph-container')
            .append('svg')
            .attr('width', width)
            .attr('height', height);

        // 创建力导向图
        const simulation = d3.forceSimulation(graphData.nodes)
            .force('link', d3.forceLink(graphData.links).id(d => d.id).distance(100))
            .force('charge', d3.forceManyBody().strength(-300))
            .force('center', d3.forceCenter(width / 2, height / 2))
            .force('collision', d3.forceCollide().radius(30));

        // 绘制连线
        const link = svg.append('g')
            .selectAll('line')
            .data(graphData.links)
            .enter()
            .append('line')
            .attr('class', 'link')
            .attr('stroke-width', d => Math.sqrt(d.weight));

        // 绘制节点
        const node = svg.append('g')
            .selectAll('g')
            .data(graphData.nodes)
            .enter()
            .append('g')
            .attr('class', 'node')
            .call(d3.drag()
                .on('start', dragstarted)
                .on('drag', dragged)
                .on('end', dragended));

        // 节点颜色基于风险等级
        const colorScale = d3.scaleOrdinal()
            .domain(['high', 'medium', 'low'])
            .range(['#d32f2f', '#f57c00', '#388e3c']);

        node.append('circle')
            .attr('r', d => {
                // 根据流转量调整节点大小
                const balance = d.balance || { total: 0 };
                return 10 + Math.min(balance.total / 10, 15);
            })
            .attr('fill', d => {
                // 根据领地指数确定风险等级
                const ti = territoryData.find(t => t.dept_id === d.id);
                if (ti) {
                    if (ti.overall_score > 0.6) return colorScale('high');
                    if (ti.overall_score > 0.3) return colorScale('medium');
                }
                return colorScale('low');
            });

        node.append('text')
            .attr('dx', 15)
            .attr('dy', 4)
            .text(d => d.name);

        // 添加工具提示
        const tooltip = d3.select('#tooltip');

        node.on('mouseover', (event, d) => {
            const ti = territoryData.find(t => t.dept_id === d.id);
            let content = `<strong>${d.name}</strong><br>`;
            content += `ID: ${d.id}<br>`;
            if (d.balance) {
                content += `转入: ${d.balance.transfer_in}<br>`;
                content += `转出: ${d.balance.transfer_out}<br>`;
                content += `净流转: ${d.balance.balance > 0 ? '+' : ''}${d.balance.balance}`;
            }
            if (ti) {
                content += `<br>领地指数: ${ti.overall_score.toFixed(3)}`;
            }
            tooltip.html(content)
                .style('display', 'block')
                .style('left', (event.pageX + 10) + 'px')
                .style('top', (event.pageY - 10) + 'px');
        })
        .on('mouseout', () => {
            tooltip.style('display', 'none');
        })
        .on('mousemove', (event) => {
            tooltip
                .style('left', (event.pageX + 10) + 'px')
                .style('top', (event.pageY - 10) + 'px');
        });

        // 更新位置
        simulation.on('tick', () => {
            link
                .attr('x1', d => d.source.x)
                .attr('y1', d => d.source.y)
                .attr('x2', d => d.target.x)
                .attr('y2', d => d.target.y);

            node.attr('transform', d => `translate(${d.x},${d.y})`);
        });

        // 拖拽函数
        function dragstarted(event) {
            if (!event.active) simulation.alphaTarget(0.3).restart();
            event.subject.fx = event.subject.x;
            event.subject.fy = event.subject.y;
        }

        function dragged(event) {
            event.subject.fx = event.x;
            event.subject.fy = event.y;
        }

        function dragended(event) {
            if (!event.active) simulation.alphaTarget(0);
            event.subject.fx = null;
            event.subject.fy = null;
        }
    </script>
</body>
</html>"""

    def _build_territory_table_rows(self, territory_index: list) -> str:
        """构建科室排名表格行.

        Args:
            territory_index: 领地指数列表（已排序）

        Returns:
            HTML表格行
        """
        rows = []
        for i, ti in enumerate(territory_index, 1):
            # 确定风险等级
            if ti.overall_score > 0.6:
                risk_class = "high"
                risk_badge = '<span class="badge badge-high">高风险</span>'
            elif ti.overall_score > 0.3:
                risk_class = "medium"
                risk_badge = '<span class="badge badge-medium">中风险</span>'
            else:
                risk_class = "low"
                risk_badge = '<span class="badge badge-low">低风险</span>'

            row = f"""
                    <tr>
                        <td>{i}</td>
                        <td>{ti.dept_name} ({ti.dept_id})</td>
                        <td>{ti.overall_score:.3f}</td>
                        <td>{ti.barrier_score:.3f}</td>
                        <td>{ti.rejection_score:.3f}</td>
                        <td>{ti.los_score:.3f}</td>
                        <td>{risk_badge}</td>
                    </tr>"""
            rows.append(row)

        return "\n".join(rows)

    def _build_barrier_alerts(self, barrier_report: BarrierReport) -> str:
        """构建壁垒告警列表.

        Args:
            barrier_report: 壁垒检测报告

        Returns:
            HTML告警列表
        """
        alerts = []

        # 单向壁垒告警
        for barrier in barrier_report.one_way_barriers:
            if barrier.get("type") == "only_out":
                alerts.append(f"""
                    <li class="alert-item critical">
                        <strong>单向流转壁垒 (只出不进)</strong><br>
                        科室 {barrier.get("dept_id")} {barrier.get("dept_name", "")} 转出量远大于转入量，
                        存在患者流转障碍。转入/转出比: {barrier.get("balance_ratio", 0):.2f}
                    </li>""")
            elif barrier.get("type") == "only_in":
                alerts.append(f"""
                    <li class="alert-item warning">
                        <strong>单向流转壁垒 (只进不出)</strong><br>
                        科室 {barrier.get("dept_id")} {barrier.get("dept_name", "")} 转入量远大于转出量，
                        可能存在留院过久问题。转入/转出比: {barrier.get("balance_ratio", 0):.2f}
                    </li>""")

        # 转科延迟告警
        for delay in barrier_report.transfer_delays[:10]:  # 只显示前10个
            if delay.get("is_outlier"):
                alerts.append(f"""
                    <li class="alert-item warning">
                        <strong>转科延迟异常</strong><br>
                        科室 {delay.get("dept_id")} {delay.get("dept_name", "")} 平均延迟 {delay.get("avg_delay_days", 0):.1f} 天，
                        最长延迟 {delay.get("max_delay_days", 0):.1f} 天
                    </li>""")

        # 循环转科告警
        for loop in barrier_report.referral_loops[:5]:  # 只显示前5个
            alerts.append(f"""
                <li class="alert-item critical">
                    <strong>患者循环转科</strong><br>
                    患者 {loop.get("patient_id")} 在科室间循环转圈:
                    {" -> ".join(loop.get("loop", []))}
                </li>""")

        return "\n".join(alerts) if alerts else ""

    def generate_report(
        self,
        analysis_result: AnalysisResult,
        output_path: str,
        title: Optional[str] = None,
    ) -> str:
        """生成HTML报告.

        Args:
            analysis_result: 完整分析结果
            output_path: 输出HTML文件路径
            title: 报告标题

        Returns:
            生成的HTML文件路径
        """
        template = self._load_template()

        # 准备数据
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 计算风险等级统计
        high_risk = sum(1 for t in analysis_result.territory_index if t.overall_score > 0.6)
        medium_risk = sum(1 for t in analysis_result.territory_index if 0.3 < t.overall_score <= 0.6)
        low_risk = sum(1 for t in analysis_result.territory_index if t.overall_score <= 0.3)

        # 获取图数据
        graph_dict = analysis_result.transfer_graph.to_dict()
        graph_json = json.dumps(graph_dict, ensure_ascii=False)

        # 获取领地指数数据
        territory_json = json.dumps([t.to_dict() for t in analysis_result.territory_index], ensure_ascii=False)

        # 构建壁垒告警
        barrier_alerts = self._build_barrier_alerts(analysis_result.barrier_report)
        barriers_exist = analysis_result.barrier_report.has_barriers()

        # 替换模板变量
        html = template
        html = html.replace("{{TITLE}}", title or "患者流转\"领地保护\"行为分析报告")
        html = html.replace("{{GENERATED_AT}}", now)
        html = html.replace("{{DATA_PERIOD}}", "近一年数据")
        html = html.replace("{{DEPT_COUNT}}", str(len(analysis_result.department_stats)))
        html = html.replace("{{TRANSFER_COUNT}}", str(len(analysis_result.transfer_records)))
        html = html.replace("{{CONSULTATION_COUNT}}", str(len(analysis_result.consultations)))
        html = html.replace("{{HIGH_RISK_COUNT}}", str(high_risk))
        html = html.replace("{{MEDIUM_RISK_COUNT}}", str(medium_risk))
        html = html.replace("{{GRAPH_JSON}}", graph_json)
        html = html.replace("{{TERRITORY_JSON}}", territory_json)
        html = html.replace("{{TERRITORY_TABLE_ROWS}}", self._build_territory_table_rows(analysis_result.territory_index))
        html = html.replace("{{BARRIER_ALERTS}}", barrier_alerts)
        html = html.replace("{{BARRIERS_EXIST}}", "true" if barriers_exist else "false")
        html = html.replace("{{VERSION}}", "1.0.0")

        # 写入文件
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(html, encoding="utf-8")

        return str(output)


def generate_html_report(
    analysis_result: AnalysisResult,
    output_path: str,
    template_path: Optional[str] = None,
) -> str:
    """便捷函数：生成HTML报告.

    Args:
        analysis_result: 完整分析结果
        output_path: 输出HTML文件路径
        template_path: 可选的模板路径

    Returns:
        生成的HTML文件路径
    """
    generator = HTMLReportGenerator(template_path)
    return generator.generate_report(analysis_result, output_path)


if __name__ == "__main__":
    # 测试代码
    import sys
    from pathlib import Path

    project_root = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(project_root))

    from src.python.sample_data_generator import generate_transfer_records, generate_consultations, DEPARTMENTS
    from src.python.data_loader import load_all_data
    from src.python.graph_builder import build_transfer_graph
    from src.python.consultation_analyzer import analyze_consultations
    from src.python.barrier_detector import detect_barriers
    from src.python.los_analyzer import analyze_los
    from src.python.territory_index import calculate_territory_index

    # 生成测试数据
    print("生成测试数据...")
    transfers = generate_transfer_records(200)
    consultations = generate_consultations(100)

    # 构建图
    G = build_transfer_graph(transfers)

    # 执行分析
    print("执行分析...")
    dept_stats = {}
    for dept in DEPARTMENTS:
        dept_stats[dept["id"]] = DepartmentStats(
            dept_id=dept["id"],
            name=dept["name"],
        )

    barrier_report = detect_barriers(transfers, G)
    territory_result = calculate_territory_index(
        dept_stats=dept_stats,
        barrier_report=barrier_report,
        consultations=consultations,
    )

    # 创建分析结果
    analysis_result = AnalysisResult(
        transfer_records=transfers,
        consultations=consultations,
        department_stats=dept_stats,
        transfer_graph=G,
        barrier_report=barrier_report,
        territory_index=territory_result.rankings,
    )

    # 生成报告
    print("生成HTML报告...")
    generator = HTMLReportGenerator()
    output = generator.generate_report(
        analysis_result,
        project_root / "output" / "test_report.html",
    )

    print(f"报告已生成: {output}")