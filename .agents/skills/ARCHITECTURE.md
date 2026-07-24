# Architecture and Data Model

## Pipeline

* **Agent 1 (Parser Agent) / Agent 2 (Pattern Agent - Deterministic):**
  * Uses Tree-sitter for an AST-based structural map (files, functions, classes, imports, dependency graph). Must be fast, 100% deterministic, and make zero LLM calls.
  * Cyclomatic complexity (via radon or equivalent), duplicate detection via token hashing, length metrics, dependency cycles.
  * **Deletion-Candidate Score**: Flag publicly exported functions/classes/variables that are never referenced in the repo's dependency graph.
  * **Architectural Fitness Functions**: Accept user-defined plain-text rules (e.g., "the domain folder must not import from infrastructure") and check them deterministically against the AST graph.
  * **Hotspot Analysis (Highest Risk Signal)**: Query the GitHub API for file commit history (last 90 days, distinct authors, original author active status). Combine this with complexity/duplication metrics to identify "knowledge vacuums".
  * Layer B (LLM-assisted): Runs ONLY on the top-flagged subset from Layer A. Detects god classes, misleading names, architectural leaks. Must output confidence levels and a "counter-consideration" (why a pattern might be intentional).

* **Agent 3 (Refactor Agent):**
  * Generates real before/after code diffs for actionable findings with plain-language explanations. Never use synthetic examples.
  * **Blast-Radius / Reverse-Dependency View**: Always show which other files import/call the modified code alongside the diff.
  * **Diff Tiering (Trust-Critical)**:
    * *Default/Always-on*: Deterministic Tree-sitter transforms only (dead code removal, exact duplication extraction).
    * *Opt-in / Button-gated*: LLM-generated structural changes. Must include a visible warning banner ("Unverified suggestion — requires review and test coverage") and distinct styling from verified deterministic diffs.
  * **Patch Correctness Score** (for AI diffs only): Score based on (a) file parses/compiles, (b) repo tests pass (if applicable), (c) secondary LLM intent-preservation check.

* **Agent 4 (Scoring Agent) / UI Layer:**
  * Shift primary UI from a single aggregate score to a **Risk Matrix** (category breakdown paired with Hotspot risk signal). Keep aggregate score secondary.
  * **False-Positive Tracking**: Allow users to dismiss flagged issues to tune the semantic heuristic over time (accounting for large files being disproportionately flagged).
  * Aggregates findings and generates an executive summary.

## Data Model Entities
- `AnalysisJob`
- `ParsedStructure`
- `Finding`
- `RefactorSuggestion`
- `HealthScore`

## Data Integrity Rule (Non-Negotiable)
All analysis must run on real, live data via shallow-cloned public repos or pasted snippets. Never fabricate findings, mock data, or hardcode scores. Fail explicitly if parsing fails.
