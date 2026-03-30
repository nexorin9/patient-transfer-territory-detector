#!/usr/bin/env python
"""Graph analysis CLI runner.

This script is called by the Node.js CLI to run graph analysis.
Supports multiple output formats: ascii, json, matrix (adjacency matrix).
"""

import sys
import json
import argparse
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.python.sample_data_generator import generate_transfer_records, DEPARTMENTS
from src.python.graph_builder import (
    build_transfer_graph,
    get_graph_summary,
    get_department_centrality,
    get_transfer_balance,
    get_top_flow_pairs,
)
from src.python.graph_visualizer import (
    ascii_graph_output,
    json_graph_output,
    adjacency_matrix_output,
    matrix_as_text,
)


def main():
    """Run graph analysis and output results."""
    parser = argparse.ArgumentParser(description='Graph analysis for patient transfer')
    parser.add_argument('--format', '-f', choices=['ascii', 'json', 'matrix', 'text'],
                        default='ascii', help='Output format')
    parser.add_argument('--top-n', type=int, default=10,
                        help='Number of top items to show')
    parser.add_argument('--output', '-o', type=str, default=None,
                        help='Output file path (if not specified, output to stdout)')

    # Pass all arguments after script name to argparse
    args = parser.parse_args(sys.argv[1:] if len(sys.argv) > 1 else [])

    # Generate sample data
    transfers = generate_transfer_records(100)

    # Build graph
    G = build_transfer_graph(transfers)

    # Department name mapping
    dept_names = {d["id"]: d["name"] for d in DEPARTMENTS}

    # Generate output based on format
    if args.format == 'ascii':
        output = ascii_graph_output(G, top_n=args.top_n, show_weights=True, dept_names=dept_names)
    elif args.format == 'json':
        output = json_graph_output(G, dept_names=dept_names,
                                   include_centrality=True, include_balance=True)
    elif args.format in ('matrix', 'text'):
        output = matrix_as_text(G, dept_names=dept_names, max_display=20)
    else:
        # Default JSON format for backward compatibility
        results = {
            "summary": get_graph_summary(G),
            "centrality": get_department_centrality(G),
            "balance": get_transfer_balance(G),
            "top_flow_pairs": [
                {"from": f, "to": t, "weight": w}
                for f, t, w in get_top_flow_pairs(G, 10)
            ],
        }
        output = json.dumps(results, ensure_ascii=False, indent=2)

    # Write output
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(output)
        print(f"Output written to: {args.output}", file=sys.stderr)
    else:
        print(output)


if __name__ == "__main__":
    main()