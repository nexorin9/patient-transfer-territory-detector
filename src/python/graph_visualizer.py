"""Graph visualizer for patient transfer network analysis.

提供多种格式的流转拓扑图可视化输出：
- ASCII 艺术风格文本图
- JSON 格式（供 D3.js 等前端可视化库使用）
- 邻接矩阵
"""

import json
import networkx as nx
import numpy as np
from typing import Optional


def ascii_graph_output(
    G: nx.DiGraph,
    top_n: int = 15,
    show_weights: bool = True,
    dept_names: Optional[dict] = None,
) -> str:
    """生成 ASCII 格式的流转拓扑图.

    Args:
        G: 流转拓扑图
        top_n: 显示前 N 个高流转边
        show_weights: 是否显示边权重（流转次数）
        dept_names: 科室ID到名称的映射字典

    Returns:
        ASCII 格式的图可视化字符串
    """
    if len(G.nodes()) == 0:
        return "图为空，无节点数据"

    lines = []
    lines.append("=" * 70)
    lines.append("                    科室流转拓扑图 (ASCII)")
    lines.append("=" * 70)

    # 图基本统计
    summary = {
        "node_count": G.number_of_nodes(),
        "edge_count": G.number_of_edges(),
        "density": round(nx.density(G), 4),
    }
    lines.append(f"\n节点数（科室）: {summary['node_count']}")
    lines.append(f"边数（流转关系）: {summary['edge_count']}")
    lines.append(f"图密度: {summary['density']}")

    # 计算各节点流转量并排序
    node_flows = {}
    for node in G.nodes():
        in_w = G.in_degree(node, weight='weight')
        out_w = G.out_degree(node, weight='weight')
        node_flows[node] = {
            "in": in_w,
            "out": out_w,
            "total": in_w + out_w,
        }

    sorted_nodes = sorted(node_flows.items(), key=lambda x: x[1]["total"], reverse=True)

    # 高流转节点（按流转总量）
    lines.append("\n" + "-" * 70)
    lines.append("高流转量科室排名 (Top 15)")
    lines.append("-" * 70)
    lines.append(f"{'排名':<4} {'科室ID':<8} {'科室名称':<10} {'转入':<6} {'转出':<6} {'总量':<6}")
    lines.append("-" * 70)

    for i, (dept_id, flows) in enumerate(sorted_nodes[:15], 1):
        name = dept_names.get(dept_id, dept_id) if dept_names else dept_id
        lines.append(
            f"{i:<4} {dept_id:<8} {name[:8]:<10} {flows['in']:<6} {flows['out']:<6} {flows['total']:<6}"
        )

    # 高流转边（科室对）
    edges_with_weight = [
        (u, v, d.get('weight', 1))
        for u, v, d in G.edges(data=True)
    ]
    edges_with_weight.sort(key=lambda x: x[2], reverse=True)

    lines.append("\n" + "-" * 70)
    lines.append("高流转科室对 (Top 15)")
    lines.append("-" * 70)

    for i, (from_dept, to_dept, weight) in enumerate(edges_with_weight[:15], 1):
        from_name = dept_names.get(from_dept, from_dept) if dept_names else from_dept
        to_name = dept_names.get(to_dept, to_dept) if dept_names else to_dept
        lines.append(
            f"{i:>2}. {from_name}({from_dept}) --> {to_name}({to_dept})  [流转 {weight} 次]"
        )

    # 流转方向可视化（简化的 ASCII art）
    lines.append("\n" + "-" * 70)
    lines.append("流转方向矩阵 (简图)")
    lines.append("-" * 70)

    # 找出流转不平衡的科室（净转入 vs 净转出）
    balance_info = []
    for node in G.nodes():
        in_w = G.in_degree(node, weight='weight')
        out_w = G.out_degree(node, weight='weight')
        balance = in_w - out_w
        balance_info.append((node, balance, in_w, out_w))

    # 按净转出排序（只出不进的）
    dominant_out = sorted([x for x in balance_info if x[1] < -5], key=lambda x: x[1])[:5]
    # 按净转入排序（只进不出的）
    dominant_in = sorted([x for x in balance_info if x[1] > 5], key=lambda x: -x[1])[:5]

    if dominant_out:
        lines.append("\n净转出科室（只出不进）:")
        for dept_id, balance, in_w, out_w in dominant_out:
            name = dept_names.get(dept_id, dept_id) if dept_names else dept_id
            lines.append(f"  {name}: 转出 {out_w} > 转入 {in_w}, 净转出 {-balance}")

    if dominant_in:
        lines.append("\n净转入科室（只进不出）:")
        for dept_id, balance, in_w, out_w in dominant_in:
            name = dept_names.get(dept_id, dept_id) if dept_names else dept_id
            lines.append(f"  {name}: 转入 {in_w} > 转出 {out_w}, 净转入 {balance}")

    # 生成简化的 ASCII 流转图
    lines.append("\n" + "-" * 70)
    lines.append("流转关系简图")
    lines.append("-" * 70)
    lines.append("(仅显示主要流转路径，权重 >= 3)")
    lines.append("")

    top_edges = [(u, v, w) for u, v, w in edges_with_weight if w >= 3][:20]

    if top_edges:
        # 找出涉及的节点
        involved_nodes = set()
        for u, v, w in top_edges:
            involved_nodes.add(u)
            involved_nodes.add(v)

        # 构建节点位置（简化布局）
        node_list = sorted(list(involved_nodes))
        n = len(node_list)
        if n > 0:
            # 左右两列布局
            mid = (n + 1) // 2
            left_nodes = node_list[:mid]
            right_nodes = node_list[mid:]

            for i, node in enumerate(left_nodes):
                name = dept_names.get(node, node) if dept_names else node
                lines.append(f"  {name:<12} --> ")

                # 找从这个节点出去的边
                out_edges = [(v, w) for u, v, w in top_edges if u == node]
                if out_edges:
                    out_edges.sort(key=lambda x: x[1], reverse=True)
                    connections = ", ".join([
                        f"{dept_names.get(v, v) if dept_names else v}({w})"
                        for v, w in out_edges[:3]
                    ])
                    lines.append(connections)
                else:
                    lines.append("")

            if right_nodes:
                lines.append("")
                for i, node in enumerate(right_nodes):
                    name = dept_names.get(node, node) if dept_names else node

                    # 找进入这个节点的边
                    in_edges = [(u, w) for u, v, w in top_edges if v == node]
                    if in_edges:
                        in_edges.sort(key=lambda x: x[1], reverse=True)
                        connections = ", ".join([
                            f"{dept_names.get(u, u) if dept_names else u}({w})"
                            for u, w in in_edges[:3]
                        ])
                        lines.append(f"  {name:<12} <-- {connections}")
                    else:
                        lines.append(f"  {name:<12}")

    lines.append("\n" + "=" * 70)
    return "\n".join(lines)


def json_graph_output(
    G: nx.DiGraph,
    dept_names: Optional[dict] = None,
    include_centrality: bool = True,
    include_balance: bool = True,
) -> str:
    """生成 JSON 格式的图数据，供 D3.js 等前端可视化库使用.

    Args:
        G: 流转拓扑图
        dept_names: 科室ID到名称的映射字典
        include_centrality: 是否包含中心性指标
        include_balance: 是否包含流转平衡信息

    Returns:
        JSON 格式的图数据字符串
    """
    import networkx as nx

    # 计算中心性指标
    centrality = {}
    if include_centrality and len(G.nodes()) > 0:
        try:
            pagerank = nx.pagerank(G, weight='weight')
            in_degrees = dict(G.in_degree(weight='weight'))
            out_degrees = dict(G.out_degree(weight='weight'))
            betweenness = nx.betweenness_centrality(G, weight='weight')

            for node in G.nodes():
                centrality[node] = {
                    "pagerank": round(pagerank.get(node, 0), 4),
                    "in_degree": in_degrees.get(node, 0),
                    "out_degree": out_degrees.get(node, 0),
                    "betweenness": round(betweenness.get(node, 0), 4),
                }
        except Exception:
            centrality = {node: {} for node in G.nodes()}

    # 计算流转平衡
    balance = {}
    if include_balance:
        for node in G.nodes():
            in_w = G.in_degree(node, weight='weight')
            out_w = G.out_degree(node, weight='weight')
            bal = in_w - out_w
            total = in_w + out_w
            balance[node] = {
                "transfer_in": in_w,
                "transfer_out": out_w,
                "balance": bal,
                "balance_ratio": round(bal / (total + 1), 4),
            }

    # 构建节点列表
    nodes = []
    for node in G.nodes():
        node_data = {
            "id": node,
            "name": dept_names.get(node, node) if dept_names else node,
        }

        if include_centrality and node in centrality:
            node_data["centrality"] = centrality[node]

        if include_balance and node in balance:
            node_data["balance"] = balance[node]

        nodes.append(node_data)

    # 构建边列表
    links = []
    for u, v, data in G.edges(data=True):
        link = {
            "source": u,
            "target": v,
            "weight": data.get('weight', 1),
        }
        links.append(link)

    # 构建完整图数据
    graph_data = {
        "nodes": nodes,
        "links": links,
        "metadata": {
            "node_count": len(nodes),
            "link_count": len(links),
            "density": round(nx.density(G), 4) if len(G.nodes()) > 0 else 0,
        }
    }

    return json.dumps(graph_data, ensure_ascii=False, indent=2)


def adjacency_matrix_output(
    G: nx.DiGraph,
    dept_names: Optional[dict] = None,
) -> str:
    """生成科室流转邻接矩阵.

    Args:
        G: 流转拓扑图
        dept_names: 科室ID到名称的映射字典

    Returns:
        JSON 格式的邻接矩阵数据字符串
    """
    if len(G.nodes()) == 0:
        return json.dumps({"error": "图为空"}, ensure_ascii=False)

    # 获取排序后的节点列表
    nodes = sorted(list(G.nodes()))
    n = len(nodes)

    # 创建节点索引映射
    node_to_idx = {node: i for i, node in enumerate(nodes)}

    # 构建邻接矩阵
    matrix = np.zeros((n, n), dtype=int)
    for u, v, data in G.edges(data=True):
        i = node_to_idx[u]
        j = node_to_idx[v]
        matrix[i][j] = data.get('weight', 1)

    # 计算出入度
    in_degrees = dict(G.in_degree(weight='weight'))
    out_degrees = dict(G.out_degree(weight='weight'))

    # 构建节点信息列表
    node_info = []
    for node in nodes:
        info = {
            "id": node,
            "name": dept_names.get(node, node) if dept_names else node,
            "index": node_to_idx[node],
            "in_degree": in_degrees.get(node, 0),
            "out_degree": out_degrees.get(node, 0),
        }
        node_info.append(info)

    # 构建边信息列表
    edges_info = []
    for u, v, data in G.edges(data=True):
        edges_info.append({
            "source": u,
            "source_name": dept_names.get(u, u) if dept_names else u,
            "target": v,
            "target_name": dept_names.get(v, v) if dept_names else v,
            "weight": data.get('weight', 1),
        })

    # 按权重降序排序
    edges_info.sort(key=lambda x: x["weight"], reverse=True)

    result = {
        "nodes": node_info,
        "adjacency_matrix": matrix.tolist(),
        "edges": edges_info,
        "metadata": {
            "size": n,
            "total_edges": len(edges_info),
            "total_transfers": int(matrix.sum()),
        }
    }

    return json.dumps(result, ensure_ascii=False, indent=2)


def matrix_as_text(G: nx.DiGraph, dept_names: Optional[dict] = None, max_display: int = 20) -> str:
    """生成文本格式的邻接矩阵（用于终端显示）.

    Args:
        G: 流转拓扑图
        dept_names: 科室ID到名称的映射字典
        max_display: 最大显示行列数

    Returns:
        文本格式的邻接矩阵
    """
    if len(G.nodes()) == 0:
        return "图为空，无节点数据"

    # 获取排序后的节点列表
    nodes = sorted(list(G.nodes()))
    n = len(nodes)

    # 如果节点太多，进行采样或截断
    display_nodes = nodes[:max_display]
    display_n = len(display_nodes)

    # 创建节点索引映射
    node_to_idx = {node: i for i, node in enumerate(nodes)}

    # 构建邻接矩阵
    matrix = np.zeros((n, n), dtype=int)
    for u, v, data in G.edges(data=True):
        if u in node_to_idx and v in node_to_idx:
            i = node_to_idx[u]
            j = node_to_idx[v]
            matrix[i][j] = data.get('weight', 1)

    lines = []
    lines.append("=" * 70)
    lines.append("                    科室流转邻接矩阵")
    lines.append("=" * 70)

    # 表头
    header = "        " + "".join([f"{dept_names.get(d, d)[:4]:>5}" for d in display_nodes])
    lines.append(header)
    lines.append(" " * 8 + "-" * (display_n * 5))

    # 矩阵行
    for i, node in enumerate(display_nodes):
        name = dept_names.get(node, node)[:4] if dept_names else node[:4]
        row = matrix[i, :display_n]
        row_str = "".join([f"{v:>5}" for v in row])
        lines.append(f"{name:>8} {row_str}")

    if n > max_display:
        lines.append(f"\n... (共 {n} 个科室，仅显示前 {max_display} 个)")

    lines.append("\n说明: 矩阵元素表示从行科室到列科室的流转次数")
    lines.append("=" * 70)

    return "\n".join(lines)


if __name__ == "__main__":
    # 测试代码
    import sys
    from pathlib import Path

    project_root = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(project_root))

    from src.python.sample_data_generator import generate_transfer_records, DEPARTMENTS
    from src.python.graph_builder import build_transfer_graph

    # 生成测试数据
    transfers = generate_transfer_records(100)
    G = build_transfer_graph(transfers)

    # 科室名称映射
    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}

    print("=== ASCII 图输出 ===")
    print(ascii_graph_output(G, top_n=10, dept_names=dept_names))

    print("\n=== JSON 图输出 (节点和边) ===")
    json_output = json_graph_output(G, dept_names=dept_names)
    data = json.loads(json_output)
    print(f"节点数: {len(data['nodes'])}, 边数: {len(data['links'])}")

    print("\n=== 邻接矩阵 (文本格式) ===")
    print(matrix_as_text(G, dept_names=dept_names, max_display=10))

    print("\n=== 邻接矩阵 (JSON格式, 前3条边) ===")
    matrix_json = adjacency_matrix_output(G, dept_names=dept_names)
    matrix_data = json.loads(matrix_json)
    print(f"矩阵大小: {matrix_data['metadata']['size']}x{matrix_data['metadata']['size']}")
    print(f"总流转次数: {matrix_data['metadata']['total_transfers']}")