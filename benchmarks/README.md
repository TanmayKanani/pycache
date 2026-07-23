# Benchmarks

Run the quick suite during development:

```bash
PYTHONPATH=src python benchmarks/benchmark.py --quick
```

Run the fuller suite and save JSON evidence:

```bash
PYTHONPATH=src python benchmarks/benchmark.py \
  --json benchmarks/results/latest.json
```

The suite measures different questions separately:

1. **Throughput:** cost of the abstraction relative to `functools.lru_cache`.
2. **Hit rate:** policy quality under Zipfian traffic.
3. **Latency:** mean and tail latency for cached hits.
4. **Memory:** approximate tracked bytes per entry with `tracemalloc`.
5. **Contention:** exact policy coordination versus independent shards.

Do not copy results between machines. Commit the command, Python version and
hardware context with every number used in the README or resume.
