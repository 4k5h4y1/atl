"""
Run: python -m atl.eval.benchmark --cases atl/eval/fixtures/ --output reports/
"""
import argparse
import asyncio
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="ATL Benchmark Runner")
    parser.add_argument("--cases", type=Path, default=Path("atl/eval/fixtures/"),
                        help="Directory containing benchmark case fixtures")
    parser.add_argument("--output", type=Path, default=Path("reports/"),
                        help="Directory for output reports")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Print verbose output")
    args = parser.parse_args()

    asyncio.run(run_benchmark(args.cases, args.output, args.verbose))


async def run_benchmark(cases_dir: Path, output_dir: Path, verbose: bool = False):
    from atl.eval.benchmark import BenchmarkLoader, BenchmarkRunner
    from atl.eval.scorer import BenchmarkScorer
    from atl.eval.reporter import BenchmarkReporter

    print(f"Loading benchmark cases from: {cases_dir}")
    loader = BenchmarkLoader()
    cases = loader.load_cases(cases_dir)
    print(f"Loaded {len(cases)} benchmark cases")

    print("Running benchmark...")
    runner = BenchmarkRunner()
    results = await runner.run_all(cases)

    print("Scoring results...")
    scorer = BenchmarkScorer()
    metrics = scorer.score(results)

    reporter = BenchmarkReporter()
    reporter.print_summary(metrics)

    report_path = reporter.generate(metrics, output_dir)
    print(f"Report saved to: {report_path}")

    # Exit with non-zero if targets not met
    import sys
    if metrics.invalid_command_rate > 0:
        print("FAIL: Invalid command rate > 0%")
        sys.exit(1)


if __name__ == "__main__":
    main()
