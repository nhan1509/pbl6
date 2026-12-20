"""Run the same live line pipeline with a bounded benchmark window."""

from line_test import main

if __name__ == "__main__":
    raise SystemExit(main(benchmark_default=30))
