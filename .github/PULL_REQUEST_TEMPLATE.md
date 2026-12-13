## Summary

- What changed?
- Which rule IDs (`CG001`–`CG005`), CLI commands, or MCP contracts are affected?

## Verification

- [ ] `PYTHONPATH=src python -B -m unittest discover -s tests -v`
- [ ] `python -B examples/run_demo.py`
- [ ] Includes benign false-positive counterexamples for any new detection rule
- [ ] Zero third-party runtime dependencies added
