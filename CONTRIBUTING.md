# Contributing to cloakgate

Thank you for helping keep coding agents safe from hidden prompt injections.

## Ground Rules

1. **Zero third-party runtime dependencies**: keep `src/cloakgate/` on the Python 3.11+ standard library.
2. **Deterministic & offline**: rules must never invoke network requests, LLMs, or shell execution on untrusted input.
3. **Counterexamples required**: every new rule or heuristic must include both positive attack fixtures and benign false-positive counterexamples in `tests/`.

## Running Tests Locally

```bash
PYTHONPATH=src python -B -m unittest discover -s tests -v
python -B examples/run_demo.py
```
