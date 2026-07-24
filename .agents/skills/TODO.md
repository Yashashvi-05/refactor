# Feature Roadmap

## MVP / MVP-Adjacent (Must build now)
- [x] Input handling: Public GitHub URL or snippet (No auth).
- [x] Tree-sitter integration for Python and JS/TS.
- [x] Deterministic metrics (complexity, duplication, cycles).
- [x] Cost-controlled LLM semantic scan (only on flagged files).
- [x] Before/after diff generation for top issues.
- [x] Single-page React report (score, ranked issues, expandable diffs, summary).
- [x] Exclusions (node_modules, vendored code, build artifacts).
- [x] Hotspot Analysis (complexity × git churn × ownership).
- [x] Deletion-Candidate Score (unused exports).
- [x] Architectural Fitness Functions (plain-text import rules).
- [x] Blast-Radius / Reverse-Dependency View.
- [x] Diff Tiering UI (Deterministic default vs. LLM opt-in with warnings).
- [x] Patch Correctness Score implementation.
- [ ] Risk Matrix UI (replacing single-score focus).

## Stretch Features
1. [x] Downloadable patch file / draft PR (Nearly free plumbing).
2. [ ] Re-run tracking over time (JSON score history & trend line).
3. [ ] CI/CD GitHub action integration (Gated ONLY on deterministic metrics; never LLM scores).
4. [ ] Go language support (Large ecosystem, clean boundaries. Dropping Java/Rust to focus on quality).

## Outstanding
- [ ] Live processing view streaming pipeline progress.
- [ ] Shareable permanent report links (`/report/:id`).
- [ ] Confidence-weighted issue filtering.
- [ ] Syntax-highlighted diffs with inline "why" annotations.
- [ ] Visible trust indicator (data privacy statement).
- [ ] Graceful degradation for LLM budget caps.

## Cut / Removed
- [x] Multi-repo architectural drift detection — *Cut per review: highest-risk, highest-cost for free tier, prone to false positives without cross-repo API contract inference.*
- [x] Executive-summary PDF export — *Cut per review: native browser "print to PDF" is sufficient; replace with shareable link + Open Graph preview image.*
