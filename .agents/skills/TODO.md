# Feature Roadmap

## MVP
- [x] Input handling: Public GitHub URL or snippet (No auth).
- [ ] Tree-sitter integration for Python and JS/TS.
- [ ] Deterministic metrics (complexity, duplication, cycles).
- [ ] Cost-controlled LLM semantic scan (only on flagged files).
- [ ] Before/after diff generation for top issues.
- [ ] Single-page React report (score, ranked issues, expandable diffs, summary).
- [ ] Exclusions (node_modules, vendored code, build artifacts).

## Stretch
- [ ] Go, Java, and Rust support.
- [ ] Multi-repo architectural drift detection.
- [ ] Health tracking over time (same repo re-runs).
- [ ] Downloadable patch file/draft PR.
- [ ] PDF export for executive summary.
- [ ] CI/CD GitHub action integration.

## Outstanding
- [ ] Live processing view streaming pipeline progress.
- [ ] Shareable permanent report links (`/report/:id`).
- [ ] Confidence-weighted issue filtering.
- [ ] Syntax-highlighted diffs with inline "why" annotations.
- [ ] Visible trust indicator (data privacy statement).
- [ ] Graceful degradation for LLM budget caps.
