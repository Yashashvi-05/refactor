# Refactor - Autonomous Code Review & Architecture Analysis

## Overview
Refactor is a trust-first, 4-agent code review system designed to autonomously analyze codebases for structural complexities, duplicated logic, and architectural violations. It provides a comprehensive health score and actionable refactoring suggestions, emphasizing a clear separation between deterministic checks and LLM-assisted semantic analysis.

## Features
- **Tree-sitter AST Parsing:** Robust, multi-language (Python, JS/TS, Go) parsing for deep structural understanding.
- **Deterministic Complexity Checks:** Calculates cyclomatic complexity, code duplication, and identifies dependency cycles deterministically without hallucination risks.
- **AI Refactor Diffs:** Generates real before/after code diffs with plain-language explanations using an LLM-assisted agent.
- **React Live Streaming UI:** A modern, dynamic frontend that streams analysis progress in real-time, offering an interactive Risk Matrix and actionable insights.

## Tech Stack
- **Backend:** FastAPI, Python, Tree-sitter, Anthropic Claude (for semantic analysis)
- **Frontend:** React, Vite, Vanilla CSS

## Local Setup

### 1. Start the Backend
Navigate to the backend directory, configure your environment, and start the Uvicorn server:
```bash
cd backend
export ANTHROPIC_API_KEY="your-api-key"
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

### 2. Start the Frontend
Navigate to the frontend directory, install dependencies, and start the Vite dev server:
```bash
cd frontend
npm install
npm run dev
```
