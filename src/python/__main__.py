"""Patient Transfer Territory Detector - Python CLI Entry Point.

This module provides the command-line interface for the patient transfer territory analysis.
It can be invoked as:
    python -m src.python analyze [options]
Or via the installed package:
    patient-transfer-territory-analyzer analyze [options]
"""

import sys
import json
import argparse
from pathlib import Path
from typing import Optional

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.python.sample_data_generator import generate_all_sample_data, DEPARTMENTS
from src.python.consultation_analyzer import analyze_consultations
from src.python.barrier_detector import detect_barriers
from src.python.los_analyzer import analyze_los
from src.python.territory_index import calculate_territory_index, format_territory_report, rank_departments
from src.python.graph_builder import build_transfer_graph, get_graph_summary, get_department_centrality, get_transfer_balance, get_top_flow_pairs
from src.python.graph_visualizer import ascii_graph_output, json_graph_output
from src.python.report_generator import generate_html_report
from src.python.report_generator import HTMLReportGenerator
from src.python.config import ConfigManager
from src.python.models import AnalysisResult, TransferGraph, DepartmentStats


def _barrier_report_to_dict(report) -> dict:
    """Convert BarrierReport object to dict format."""
    if isinstance(report, dict):
        return report
    result = {
        "one_way_barriers": [],
        "transfer_delays": [],
        "referral_loops": []
    }
    if hasattr(report, 'one_way_barriers'):
        for b in report.one_way_barriers:
            if hasattr(b, 'to_dict'):
                result["one_way_barriers"].append(b.to_dict())
            elif isinstance(b, dict):
                result["one_way_barriers"].append(b)
    if hasattr(report, 'transfer_delays'):
        for t in report.transfer_delays:
            if hasattr(t, 'to_dict'):
                result["transfer_delays"].append(t.to_dict())
            elif isinstance(t, dict):
                result["transfer_delays"].append(t)
    if hasattr(report, 'referral_loops'):
        result["referral_loops"] = report.referral_loops
    return result


def _run_llm_analysis(territory_result, dept_names, llm_type: str = "balanced", high_risk_only: bool = False) -> dict:
    """Run LLM analysis on territory results.

    Args:
        territory_result: TerritoryIndexResult object
        dept_names: Department name mapping
        llm_type: Type of analysis ("prosecution", "defense", "balanced", "all")
        high_risk_only: Only analyze high risk departments

    Returns:
        Dict with LLM analysis results
    """
    try:
        from src.python.llm_analyzer import LLMAnalyzer
        from src.python.llm_analyzer import format_batch_llm_report

        config = ConfigManager()
        analyzer = LLMAnalyzer(config)

        # Convert territory result to dict
        territory_dict = territory_result.to_dict() if hasattr(territory_result, 'to_dict') else territory_result

        # Run batch analysis
        batch_result = analyzer.analyze_all_departments(
            territory_result=territory_dict,
            high_risk_only=high_risk_only
        )

        # Format results based on llm_type
        result = {}
        if llm_type in ("prosecution", "all"):
            result["llm_prosecution"] = format_batch_llm_report(batch_result)
        if llm_type in ("defense", "all"):
            result["llm_defense"] = format_batch_llm_report(batch_result)
        if llm_type in ("balanced", "all"):
            # balanced uses the default format which includes all views
            result["llm_balanced"] = format_batch_llm_report(batch_result)

        return result

    except ImportError as e:
        return {"error": f"LLM模块导入失败: {str(e)}", "llm_available": False}
    except Exception as e:
        return {"error": f"LLM分析执行失败: {str(e)}", "llm_available": False}


def run_analyze(
    input_transfer: Optional[str] = None,
    input_consultation: Optional[str] = None,
    data_dir: Optional[str] = None,
    output: Optional[str] = None,
    output_format: str = "text",
    config_path: Optional[str] = None,
    use_llm: bool = False,
    llm_type: str = "balanced"
) -> str:
    """Run the full territory analysis.

    Args:
        input_transfer: Path to transfer records CSV/Excel/JSON file
        input_consultation: Path to consultation records CSV/Excel/JSON file
        data_dir: Data directory containing transfers.csv and consultations.csv
        output: Output file path (if None, output to stdout)
        output_format: Output format ("text", "json", "html")
        config_path: Path to config YAML file
        use_llm: Whether to include LLM analysis
        llm_type: Type of LLM analysis ("prosecution", "defense", "balanced")

    Returns:
        Analysis output as string
    """
    # Load config
    config = ConfigManager(config_path) if config_path else ConfigManager()

    # Department name mapping
    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}

    # Generate or load data
    if data_dir:
        # Load from data directory
        from src.python.data_adapter import load_transfer_records, load_consultations
        from pathlib import Path
        transfers_file = Path(data_dir) / "transfers.csv"
        consultations_file = Path(data_dir) / "consultations.csv"
        _transfers, _ = load_transfer_records(str(transfers_file)) if transfers_file.exists() else ([], None)
        _consultations, _ = load_consultations(str(consultations_file)) if consultations_file.exists() else ([], None)
        transfers = _transfers
        consultations = _consultations
        dept_stats = {}
        for dept in DEPARTMENTS:
            dept_stats[dept["id"]] = DepartmentStats(
                dept_id=dept["id"],
                name=dept["name"],
            )
    elif input_transfer or input_consultation:
        # Load from explicit file paths
        from src.python.data_adapter import load_transfer_records, load_consultations
        _transfers, _ = load_transfer_records(input_transfer) if input_transfer else ([], None)
        _consultations, _ = load_consultations(input_consultation) if input_consultation else ([], None)
        transfers = _transfers
        consultations = _consultations
        dept_stats = {}
        for dept in DEPARTMENTS:
            dept_stats[dept["id"]] = DepartmentStats(
                dept_id=dept["id"],
                name=dept["name"],
            )
    else:
        # Generate sample data
        data = generate_all_sample_data(n_transfers=500, n_consultations=200)
        transfers = data["transfers"]
        consultations = data["consultations"]
        dept_stats = data["department_stats"]

    # Step 1: Consultation analysis
    consultation_result = analyze_consultations(consultations, dept_names)

    # Step 2: Barrier detection
    barrier_report = detect_barriers(transfers, dept_names)
    barrier_report_dict = _barrier_report_to_dict(barrier_report)

    # Step 3: Length of stay analysis
    los_result = analyze_los(dept_stats, dept_names, barrier_report_dict)

    # Step 4: Territory index calculation
    weights = {
        "barrier_score": config.get_weight_barrier(),
        "rejection_score": config.get_weight_rejection(),
        "los_score": config.get_weight_los()
    }
    territory_result = calculate_territory_index(
        barrier_report=barrier_report_dict,
        consultation_result=consultation_result.to_dict(),
        los_result=los_result.to_dict(),
        weights=weights
    )

    # Step 5: Generate output based on format
    if output_format == "html":
        # Build graph for HTML report
        G = build_transfer_graph(transfers)
        graph_data = json_graph_output(G, dept_names=dept_names, include_centrality=True, include_balance=True)

        ranking = rank_departments(territory_result)
        html_content = generate_html_report(
            territory_result=territory_result.to_dict(),
            ranking=ranking,
            graph_data=graph_data,
            dept_names=dept_names
        )

        if output:
            output_path = Path(output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            return f"HTML report written to: {output}"
        else:
            return html_content

    elif output_format == "json":
        result_dict = territory_result.to_dict()

        # Add LLM analysis if requested
        if use_llm:
            llm_results = _run_llm_analysis(territory_result, dept_names, llm_type)
            result_dict["llm_analysis"] = llm_results

        json_output = json.dumps(result_dict, ensure_ascii=False, indent=2)

        if output:
            output_path = Path(output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(json_output)
            return f"JSON output written to: {output}"
        else:
            return json_output

    else:  # text format
        text_output = format_territory_report(territory_result)

        if use_llm:
            llm_results = _run_llm_analysis(territory_result, dept_names, llm_type)
            if "error" in llm_results:
                text_output += f"\n\n[LLM分析跳过: {llm_results['error']}]"
            else:
                text_output += "\n\n" + "=" * 70
                text_output += "\nLLM 归因分析\n"
                text_output += "=" * 70
                for key, value in llm_results.items():
                    text_output += f"\n\n【{key}】\n{value}"

        if output:
            output_path = Path(output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text_output)
            return f"Text report written to: {output}"
        else:
            return text_output


def run_graph(
    data_dir: Optional[str] = None,
    output_format: str = "ascii",
    top_n: int = 10,
    output: Optional[str] = None
) -> str:
    """Run graph analysis and output results.

    Args:
        data_dir: Data directory containing transfers.csv and consultations.csv
        output_format: Output format ("ascii", "json", "text")
        top_n: Number of top items to show
        output: Output file path

    Returns:
        Graph output as string
    """
    # Load or generate data
    if data_dir:
        from src.python.data_adapter import load_transfer_records
        from pathlib import Path
        transfers_file = Path(data_dir) / "transfers.csv"
        transfers, _ = load_transfer_records(str(transfers_file)) if transfers_file.exists() else ([], None)
    else:
        # Generate sample data
        data = generate_all_sample_data(n_transfers=500, n_consultations=200)
        transfers = data["transfers"]

    # Build graph
    G = build_transfer_graph(transfers)

    # Department name mapping
    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}

    # Generate output based on format
    if output_format == "ascii":
        graph_output = ascii_graph_output(G, top_n=top_n, show_weights=True, dept_names=dept_names)
    elif output_format == "json":
        graph_output = json_graph_output(G, dept_names=dept_names, include_centrality=True, include_balance=True)
    else:
        # Default JSON format
        results = {
            "summary": get_graph_summary(G),
            "centrality": get_department_centrality(G),
            "balance": get_transfer_balance(G),
            "top_flow_pairs": [
                {"from": f, "to": t, "weight": w}
                for f, t, w in get_top_flow_pairs(G, top_n)
            ],
        }
        graph_output = json.dumps(results, ensure_ascii=False, indent=2)

    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(graph_output)
        return f"Graph output written to: {output}"
    else:
        return graph_output


def run_report(
    input_transfer: Optional[str] = None,
    input_consultation: Optional[str] = None,
    data_dir: Optional[str] = None,
    output: Optional[str] = None,
    config_path: Optional[str] = None
) -> str:
    """Run report generation.

    Args:
        input_transfer: Path to transfer records file
        input_consultation: Path to consultation records file
        data_dir: Data directory containing transfers.csv and consultations.csv
        output: Output HTML file path
        config_path: Path to config YAML file

    Returns:
        Success message
    """
    # Load config
    config = ConfigManager(config_path) if config_path else ConfigManager()

    # Department name mapping
    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}

    # Generate or load data
    if data_dir:
        # Load from data directory
        from src.python.data_adapter import load_transfer_records, load_consultations
        from pathlib import Path
        transfers_file = Path(data_dir) / "transfers.csv"
        consultations_file = Path(data_dir) / "consultations.csv"
        _transfers, _ = load_transfer_records(str(transfers_file)) if transfers_file.exists() else ([], None)
        _consultations, _ = load_consultations(str(consultations_file)) if consultations_file.exists() else ([], None)
        transfers = _transfers
        consultations = _consultations
        dept_stats = {}
        for dept in DEPARTMENTS:
            dept_stats[dept["id"]] = DepartmentStats(
                dept_id=dept["id"],
                name=dept["name"],
            )
    elif input_transfer or input_consultation:
        from src.python.data_adapter import load_transfer_records, load_consultations
        _transfers, _ = load_transfer_records(input_transfer) if input_transfer else ([], None)
        _consultations, _ = load_consultations(input_consultation) if input_consultation else ([], None)
        transfers = _transfers
        consultations = _consultations
        dept_stats = {}
        for dept in DEPARTMENTS:
            dept_stats[dept["id"]] = DepartmentStats(
                dept_id=dept["id"],
                name=dept["name"],
            )
    else:
        data = generate_all_sample_data(n_transfers=500, n_consultations=200)
        transfers = data["transfers"]
        consultations = data["consultations"]
        dept_stats = data["department_stats"]

    # Run analysis
    consultation_result = analyze_consultations(consultations, dept_names)
    barrier_report = detect_barriers(transfers, dept_names)
    barrier_report_dict = _barrier_report_to_dict(barrier_report)

    los_result = analyze_los(dept_stats, dept_names, barrier_report_dict)

    weights = {
        "barrier_score": config.get_weight_barrier(),
        "rejection_score": config.get_weight_rejection(),
        "los_score": config.get_weight_los()
    }
    territory_result = calculate_territory_index(
        barrier_report=barrier_report_dict,
        consultation_result=consultation_result.to_dict(),
        los_result=los_result.to_dict(),
        weights=weights
    )

    # Build graph and convert to TransferGraph
    G = build_transfer_graph(transfers)
    graph_nodes = list(G.nodes())
    graph_edges = [(u, v, G[u][v].get('weight', 1)) for u, v in G.edges()]
    transfer_graph = TransferGraph(nodes=graph_nodes, edges=graph_edges)

    # Create analysis result
    analysis_result = AnalysisResult(
        transfer_records=transfers,
        consultations=consultations,
        department_stats=dept_stats,
        transfer_graph=transfer_graph,
        barrier_report=barrier_report,
        territory_index=territory_result.rankings if hasattr(territory_result, 'rankings') else [],
    )

    # Generate HTML report
    output_path = output or str(Path.cwd() / "output" / "report.html")
    generator = HTMLReportGenerator()
    result_path = generator.generate_report(analysis_result, output_path)
    return f"HTML report written to: {result_path}"


def run_stats(
    data_dir: Optional[str] = None,
    as_json: bool = False
) -> str:
    """Show data statistics summary.

    Args:
        data_dir: Data directory path containing transfers.csv and consultations.csv
        as_json: Output in JSON format

    Returns:
        Statistics output as string
    """
    from src.python.data_adapter import load_transfer_records, load_consultations
    from pathlib import Path

    # Default data directory
    if data_dir is None:
        data_dir = str(Path.cwd() / "data")

    transfers_file = Path(data_dir) / "transfers.csv"
    consultations_file = Path(data_dir) / "consultations.csv"

    if not transfers_file.exists() or not consultations_file.exists():
        # Generate sample data for stats
        data = generate_all_sample_data(n_transfers=500, n_consultations=200)
        transfers = data["transfers"]
        consultations = data["consultations"]
        dept_stats = data["department_stats"]
        data_source = "sample"
    else:
        transfers, _ = load_transfer_records(str(transfers_file))
        consultations, _ = load_consultations(str(consultations_file))
        dept_stats = {}
        for dept in DEPARTMENTS:
            dept_stats[dept["id"]] = DepartmentStats(
                dept_id=dept["id"],
                name=dept["name"],
            )
        data_source = "file"

    # Calculate statistics
    total_transfers = len(transfers)
    accepted_transfers = sum(1 for t in transfers if t.accepted)
    rejected_transfers = total_transfers - accepted_transfers

    total_consultations = len(consultations)
    accepted_consultations = sum(1 for c in consultations if c.accepted)
    rejected_consultations = total_consultations - accepted_consultations

    # Unique departments involved
    from_depts = set(t.from_dept for t in transfers)
    to_depts = set(t.to_dept for t in transfers)
    all_depts_in_transfers = from_depts | to_depts

    requester_depts = set(c.requester_dept for c in consultations)
    target_depts = set(c.target_dept for c in consultations)
    all_depts_in_consultations = requester_depts | target_depts

    all_depts = all_depts_in_transfers | all_depts_in_consultations

    if as_json:
        import json
        stats_data = {
            "data_source": data_source,
            "transfers": {
                "total": total_transfers,
                "accepted": accepted_transfers,
                "rejected": rejected_transfers,
                "acceptance_rate": round(accepted_transfers / total_transfers, 4) if total_transfers > 0 else 0
            },
            "consultations": {
                "total": total_consultations,
                "accepted": accepted_consultations,
                "rejected": rejected_consultations,
                "acceptance_rate": round(accepted_consultations / total_consultations, 4) if total_consultations > 0 else 0
            },
            "departments": {
                "involved_in_transfers": len(all_depts_in_transfers),
                "involved_in_consultations": len(all_depts_in_consultations),
                "total_unique": len(all_depts)
            }
        }
        return json.dumps(stats_data, ensure_ascii=False, indent=2)
    else:
        lines = []
        lines.append("\n" + "=" * 60)
        lines.append("数据统计摘要")
        lines.append("=" * 60)
        lines.append(f"\n数据来源: {data_source}")
        lines.append(f"\n【转科记录】")
        lines.append(f"  总记录数: {total_transfers}")
        lines.append(f"  已接受: {accepted_transfers} ({accepted_transfers/total_transfers*100:.1f}%)" if total_transfers > 0 else "  已接受: 0")
        lines.append(f"  已拒绝: {rejected_transfers} ({rejected_transfers/total_transfers*100:.1f}%)" if total_transfers > 0 else "  已拒绝: 0")
        lines.append(f"\n【会诊记录】")
        lines.append(f"  总记录数: {total_consultations}")
        lines.append(f"  已接受: {accepted_consultations} ({accepted_consultations/total_consultations*100:.1f}%)" if total_consultations > 0 else "  已接受: 0")
        lines.append(f"  已拒绝: {rejected_consultations} ({rejected_consultations/total_consultations*100:.1f}%)" if total_consultations > 0 else "  已拒绝: 0")
        lines.append(f"\n【科室覆盖】")
        lines.append(f"  涉及转科科室数: {len(all_depts_in_transfers)}")
        lines.append(f"  涉及会诊科室数: {len(all_depts_in_consultations)}")
        lines.append(f"  总计唯一科室数: {len(all_depts)}")
        lines.append("=" * 60)
        return "\n".join(lines)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Patient Transfer Territory Detector - 科室流转障碍分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Analyze command
    analyze_parser = subparsers.add_parser("analyze", help="Run full territory analysis")
    analyze_parser.add_argument(
        "--input-transfer", "-t",
        help="Path to transfer records file (CSV/Excel/JSON)"
    )
    analyze_parser.add_argument(
        "--input-consultation", "-c",
        help="Path to consultation records file (CSV/Excel/JSON)"
    )
    analyze_parser.add_argument(
        "--data-dir", "-d",
        help="Data directory containing transfers.csv and consultations.csv"
    )
    analyze_parser.add_argument(
        "--output", "-o",
        help="Output file path (if not specified, output to stdout)"
    )
    analyze_parser.add_argument(
        "--format", "-f",
        choices=["text", "json", "html"],
        default="text",
        help="Output format (default: text)"
    )
    analyze_parser.add_argument(
        "--config", "-C",
        help="Path to config YAML file"
    )
    analyze_parser.add_argument(
        "--llm",
        action="store_true",
        help="Include LLM analysis"
    )
    analyze_parser.add_argument(
        "--llm-type",
        choices=["prosecution", "defense", "balanced", "all"],
        default="balanced",
        help="Type of LLM analysis (default: balanced)"
    )
    analyze_parser.add_argument(
        "--high-risk-only",
        action="store_true",
        help="Only analyze high risk departments in LLM analysis"
    )

    # Graph command
    graph_parser = subparsers.add_parser("graph", help="Run graph analysis")
    graph_parser.add_argument(
        "--data-dir", "-d",
        help="Data directory containing transfers.csv and consultations.csv"
    )
    graph_parser.add_argument(
        "--format", "-f",
        choices=["ascii", "json", "text"],
        default="ascii",
        help="Output format (default: ascii)"
    )
    graph_parser.add_argument(
        "--top-n", "-n",
        type=int,
        default=10,
        help="Number of top items to show (default: 10)"
    )
    graph_parser.add_argument(
        "--output", "-o",
        help="Output file path (if not specified, output to stdout)"
    )

    # Report command
    report_parser = subparsers.add_parser("report", help="Generate HTML report")
    report_parser.add_argument(
        "--input-transfer", "-t",
        help="Path to transfer records file (CSV/Excel/JSON)"
    )
    report_parser.add_argument(
        "--input-consultation", "-c",
        help="Path to consultation records file (CSV/Excel/JSON)"
    )
    report_parser.add_argument(
        "--data-dir", "-d",
        help="Data directory containing transfers.csv and consultations.csv"
    )
    report_parser.add_argument(
        "--output", "-o",
        default="output/report.html",
        help="Output HTML file path (default: output/report.html)"
    )
    report_parser.add_argument(
        "--config", "-C",
        help="Path to config YAML file"
    )

    # Stats command
    stats_parser = subparsers.add_parser("stats", help="Show data statistics summary")
    stats_parser.add_argument(
        "--data-dir", "-i",
        help="Data directory path containing transfers.csv and consultations.csv"
    )
    stats_parser.add_argument(
        "--json", "-j",
        action="store_true",
        help="Output in JSON format"
    )

    # Version
    parser.add_argument(
        "--version", "-v",
        action="version",
        version="%(prog)s 1.0.0"
    )

    # Parse arguments
    args = parser.parse_args(sys.argv[1:] if len(sys.argv) > 1 else ["analyze"])

    # Execute command
    if args.command == "analyze":
        output = run_analyze(
            input_transfer=getattr(args, 'input_transfer', None),
            input_consultation=getattr(args, 'input_consultation', None),
            data_dir=getattr(args, 'data_dir', None),
            output=getattr(args, 'output', None),
            output_format=getattr(args, 'format', 'text'),
            config_path=getattr(args, 'config', None),
            use_llm=getattr(args, 'llm', False),
            llm_type=getattr(args, 'llm_type', 'balanced')
        )
        print(output)

    elif args.command == "graph":
        output = run_graph(
            data_dir=getattr(args, 'data_dir', None),
            output_format=getattr(args, 'format', 'ascii'),
            top_n=getattr(args, 'top_n', 10),
            output=getattr(args, 'output', None)
        )
        print(output)

    elif args.command == "report":
        output = run_report(
            input_transfer=getattr(args, 'input_transfer', None),
            input_consultation=getattr(args, 'input_consultation', None),
            data_dir=getattr(args, 'data_dir', None),
            output=getattr(args, 'output', None),
            config_path=getattr(args, 'config', None)
        )
        print(output)

    elif args.command == "stats":
        output = run_stats(
            data_dir=getattr(args, 'data_dir', None),
            as_json=getattr(args, 'json', False)
        )
        print(output)

    else:
        # Default to analyze if no command specified
        output = run_analyze(
            input_transfer=getattr(args, 'input_transfer', None),
            input_consultation=getattr(args, 'input_consultation', None),
            output=getattr(args, 'output', None),
            output_format=getattr(args, 'format', 'text')
        )
        print(output)


if __name__ == "__main__":
    main()