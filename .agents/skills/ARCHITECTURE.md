# Architecture and Data Model

## Pipeline

* **Agent 1 (Parser Agent):** Uses Tree-sitter for an AST-based structural map (files, functions, classes, imports, dependency graph). Must be fast, 100% deterministic, and make zero LLM calls.
* **Agent 2 (Pattern Agent):** 
  * Layer A (Deterministic): Cyclomatic complexity (via radon or equivalent), duplicate detection via token hashing, length metrics, dependency cycles.
  * Layer B (LLM-assisted): Runs ONLY on the top-flagged subset from Layer A. Detects god classes, misleading names, architectural leaks. Must output confidence levels and a "counter-consideration" (why a pattern might be intentional).
* **Agent 3 (Refactor Agent):** Generates real before/after code diffs for actionable findings with plain-language explanations. Never use synthetic examples.
* **Agent 4 (Scoring Agent):** Aggregates findings into a codebase health score, ranks by real impact, and generates an executive summary.

## Data Model Entities
- `AnalysisJob`
- `ParsedStructure`
- `Finding`
- `RefactorSuggestion`
- `HealthScore`

## Data Integrity Rule (Non-Negotiable)
All analysis must run on real, live data via shallow-cloned public repos or pasted snippets. Never fabricate findings, mock data, or hardcode scores. Fail explicitly if parsing fails.
