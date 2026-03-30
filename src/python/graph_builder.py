"""Graph builder for patient transfer network analysis.

用 NetworkX 构建科室间患者流转拓扑图，计算基础图指标。
"""

import networkx as nx
from collections import defaultdict
from typing import Optional

from .models import TransferRecord, TransferGraph


def build_transfer_graph(
    transfer_records: list[TransferRecord],
    accepted_only: bool = True
) -> nx.DiGraph:
    """用 NetworkX 构建科室间患者流转有向图.

    Args:
        transfer_records: 转科记录列表
        accepted_only: 是否只统计接受的转科（默认True）

    Returns:
        NetworkX 有向图
        - 节点: 科室ID
        - 边: 从转出科室到转入科室，权重为转科次数
    """
    G = nx.DiGraph()

    # 统计科室流转次数
    edge_weights = defaultdict(int)

    for record in transfer_records:
        if accepted_only and not record.accepted:
            continue

        edge_weights[(record.from_dept, record.to_dept)] += 1

    # 添加节点和边
    all_depts = set()
    for (from_dept, to_dept), weight in edge_weights.items():
        all_depts.add(from_dept)
        all_depts.add(to_dept)
        G.add_edge(from_dept, to_dept, weight=weight)

    # 添加孤立节点（没有流转记录的科室）
    for dept in all_depts:
        if dept not in G.nodes():
            G.add_node(dept)

    return G


def get_department_centrality(G: nx.DiGraph) -> dict:
    """计算各科室的中心性指标.

    Args:
        G: 流转拓扑图

    Returns:
        包含各项中心性指标的字典
        - dept_id: {pagerank, in_degree, out_degree, betweenness}
    """
    if len(G.nodes()) == 0:
        return {}

    # 计算 PageRank
    pagerank = nx.pagerank(G, weight='weight')

    # 计算出入度
    in_degrees = dict(G.in_degree(weight='weight'))
    out_degrees = dict(G.out_degree(weight='weight'))

    # 计算介数中心性（流转路径中的重要科室）
    betweenness = {}
    try:
        betweenness = nx.betweenness_centrality(G, weight='weight')
    except Exception:
        betweenness = {node: 0.0 for node in G.nodes()}

    # 汇总结果
    result = {}
    for node in G.nodes():
        result[node] = {
            "pagerank": round(pagerank.get(node, 0), 4),
            "in_degree": in_degrees.get(node, 0),
            "out_degree": out_degrees.get(node, 0),
            "betweenness": round(betweenness.get(node, 0), 4),
            "total_flow": in_degrees.get(node, 0) + out_degrees.get(node, 0)
        }

    return result


def get_transfer_balance(G: nx.DiGraph) -> dict:
    """计算每个科室的转入转出平衡指数.

    Args:
        G: 流转拓扑图

    Returns:
        dept_id -> {transfer_in, transfer_out, balance, balance_ratio}
        balance = transfer_in - transfer_out（正数=净转入，负数=净转出）
        balance_ratio = balance / (transfer_in + transfer_out + 1)
    """
    result = {}

    for node in G.nodes():
        in_weight = G.in_degree(node, weight='weight')
        out_weight = G.out_degree(node, weight='weight')

        balance = in_weight - out_weight
        total = in_weight + out_weight
        balance_ratio = balance / (total + 1)  # 加1避免除零

        result[node] = {
            "transfer_in": in_weight,
            "transfer_out": out_weight,
            "balance": balance,
            "balance_ratio": round(balance_ratio, 4)
        }

    return result


def get_graph_summary(G: nx.DiGraph) -> dict:
    """获取图的汇总统计信息.

    Args:
        G: 流转拓扑图

    Returns:
        包含图统计信息的字典
    """
    if len(G.nodes()) == 0:
        return {
            "node_count": 0,
            "edge_count": 0,
            "density": 0.0,
            "strongly_connected_components": 0,
        }

    return {
        "node_count": G.number_of_nodes(),
        "edge_count": G.number_of_edges(),
        "density": round(nx.density(G), 4),
        "strongly_connected_components": nx.number_strongly_connected_components(G),
    }


def get_top_flow_pairs(G: nx.DiGraph, top_n: int = 10) -> list:
    """获取流转量最高的科室对.

    Args:
        G: 流转拓扑图
        top_n: 返回前N个

    Returns:
        [(from_dept, to_dept, weight), ...] 按weight降序
    """
    edges_with_weight = [
        (u, v, d.get('weight', 1))
        for u, v, d in G.edges(data=True)
    ]

    edges_with_weight.sort(key=lambda x: x[2], reverse=True)

    return edges_with_weight[:top_n]


def graph_to_transfer_graph(G: nx.DiGraph) -> TransferGraph:
    """将 NetworkX 图转换为 TransferGraph 模型.

    Args:
        G: NetworkX 有向图

    Returns:
        TransferGraph 实例
    """
    nodes = list(G.nodes())
    edges = [
        (u, v, d.get('weight', 1))
        for u, v, d in G.edges(data=True)
    ]

    return TransferGraph(nodes=nodes, edges=edges)


if __name__ == "__main__":
    # 测试代码 - 需要设置正确的 import path
    import sys
    from pathlib import Path
    project_root = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(project_root))

    from src.python.sample_data_generator import generate_transfer_records

    # 生成模拟数据
    transfers = generate_transfer_records(100)

    # 构建图
    G = build_transfer_graph(transfers)

    # 输出统计
    print("=== 流转拓扑图统计 ===")
    summary = get_graph_summary(G)
    print(f"节点数（科室）: {summary['node_count']}")
    print(f"边数（流转关系）: {summary['edge_count']}")
    print(f"密度: {summary['density']}")
    print(f"强连通分量数: {summary['strongly_connected_components']}")

    print("\n=== 中心性指标（Top 5 by PageRank）===")
    centrality = get_department_centrality(G)
    sorted_centrality = sorted(
        centrality.items(),
        key=lambda x: x[1]['pagerank'],
        reverse=True
    )[:5]
    for dept, metrics in sorted_centrality:
        print(f"  {dept}: PageRank={metrics['pagerank']}, "
              f"入度={metrics['in_degree']}, 出度={metrics['out_degree']}")

    print("\n=== 流转平衡（Top 5 by |balance|）===")
    balance = get_transfer_balance(G)
    sorted_balance = sorted(
        balance.items(),
        key=lambda x: abs(x[1]['balance']),
        reverse=True
    )[:5]
    for dept, metrics in sorted_balance:
        print(f"  {dept}: 转入={metrics['transfer_in']}, "
              f"转出={metrics['transfer_out']}, "
              f"平衡={metrics['balance']} ({'+' if metrics['balance'] > 0 else ''}{metrics['balance_ratio']:.2%})")

    print("\n=== 高流转科室对（Top 5）===")
    top_pairs = get_top_flow_pairs(G, 5)
    for from_dept, to_dept, weight in top_pairs:
        print(f"  {from_dept} -> {to_dept}: {weight} 次")