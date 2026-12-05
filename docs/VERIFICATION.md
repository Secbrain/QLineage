# Verification report

- Python: `3.12.14` on Linux.
- Installation: editable package installation completed successfully.
- Core suite: **9 tests passed**.
- Demonstration: completed successfully.
- Smoke benchmark: completed successfully; actual rows are in `examples/verified/benchmark.csv`.
- Optional plotting: completed successfully; see `examples/verified/local-benchmark.png`.
- Python examples in the README and API guide: executed successfully.
- Local documentation and image links: checked for missing targets.
- Figures: visually checked for complete labels and figure boundaries.

The randomized oracle test includes 2,000 query comparisons. All canonical interval answers agree. The recorded smoke benchmark includes snapshot-resolution and materialization overhead.

Not executed in this verification run: `configs/scale.json`, the Docker image build, and the hosted CI matrix.
