"""
CLI Entry point for PS-066 Ambulance Dispatch and Priority Queueing Engine.
Usage:
    python main.py [--data-dir DIR] [--commands FILE] [--output-dir DIR]
"""
import argparse
import sys
import os
from engine.engine import SimulationEngine


def main():
    parser = argparse.ArgumentParser(description="PS-066 Ambulance Dispatch Engine")
    parser.add_argument(
        "--data-dir",
        default="sample-data",
        help="Path to folder containing sample CSV files (default: sample-data)",
    )
    parser.add_argument(
        "--commands",
        default=None,
        help="Path to commands.txt (default: data-dir/commands.txt)",
    )
    parser.add_argument(
        "--output-dir",
        default="outputs",
        help="Directory to write output CSV files (default: outputs)",
    )

    args = parser.parse_args()
    data_dir = args.data_dir
    commands_file = args.commands or os.path.join(data_dir, "commands.txt")
    output_dir = args.output_dir

    if not os.path.isdir(data_dir):
        print(f"Error: Data directory '{data_dir}' does not exist.", file=sys.stderr)
        sys.exit(1)

    if not os.path.isfile(commands_file):
        print(f"Error: Commands file '{commands_file}' not found.", file=sys.stderr)
        sys.exit(1)

    print(f"Initializing simulation engine with data from: {data_dir}")
    engine = SimulationEngine(data_dir)

    print(f"Processing command stream: {commands_file}")
    outputs = engine.run_simulation(commands_file, output_dir)

    print("\nSimulation completed successfully!")
    print("Generated CSV outputs:")
    for name, path in outputs.items():
        if os.path.isfile(path):
            size = os.path.getsize(path)
            with open(path, "r", encoding="utf-8") as f:
                lines = sum(1 for _ in f)
            print(f"  - {name}: {path} ({lines} rows, {size} bytes)")


if __name__ == "__main__":
    main()
