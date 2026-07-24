import os
from typing import List, Dict, Any

class ScoringAgent:
    """
    Agent 4 (Scoring Agent)
    Aggregates findings into a codebase health score, ranks by real impact, and generates an executive summary.
    """
    def __init__(self, parsed_structure, deterministic_metrics, semantic_findings, refactoring_suggestions):
        self.parsed_structure = parsed_structure
        self.metrics = deterministic_metrics
        self.semantic = semantic_findings
        self.refactors = refactoring_suggestions
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    def generate_report(self) -> Dict[str, Any]:
        # 1. Base Score calculation (Deterministic)
        score = 100
        
        total_complexity = sum([f.get("complexity", 1) for f in self.metrics.get("files", [])])
        file_count = len(self.parsed_structure.files) if self.parsed_structure.files else 1
        avg_complexity = total_complexity / file_count
        
        if avg_complexity > 10:
            score -= min(20, (avg_complexity - 10) * 2)
            
        duplicates = self.metrics.get("duplicates", [])
        score -= min(15, len(duplicates) * 3)
        
        cycles = self.metrics.get("cycles", [])
        score -= min(15, len(cycles) * 5)
        
        high_conf_issues = 0
        for sf in self.semantic:
            for issue in sf.get("findings", []):
                if issue.get("confidence", "").lower() == "high":
                    high_conf_issues += 1
        score -= min(20, high_conf_issues * 4)
        
        # Deduct heavily for syntax errors (e.g. invalid code pasted into snippet)
        total_syntax_errors = sum([getattr(f, 'syntax_errors', 0) for f in self.parsed_structure.files])
        if total_syntax_errors > 0:
            score -= min(100, total_syntax_errors * 10)
        
        score = max(0, int(score))
        
        # Calculate Blast Radius utility
        dependency_graph = self.metrics.get("dependency_graph", {})
        def get_blast_radius(fpath):
            target_module = fpath.replace('\\', '/').split('/')[-1].split('.')[0]
            count = 0
            for path, imports in dependency_graph.items():
                if path == fpath: continue
                for imp in imports:
                    stmt = imp.get("statement", "") if isinstance(imp, dict) else imp
                    if target_module in stmt:
                        count += 1
                        break
            return count
        
        # Inject deterministic diffs for deletion candidates
        for cand in self.metrics.get("deletion_candidates", []):
            self.refactors.insert(0, {
                "filepath": cand.get("filepath", "Unknown"),
                "refactors": [{
                    "issue": {
                        "issue": f"Dead Code: Unused Export '{cand['name']}'",
                        "description": f"The exported entity '{cand['name']}' is never imported or used anywhere in the repository.",
                        "confidence": "High",
                        "counter_consideration": "May be intended for external package consumers."
                    },
                    "diff": {
                        "source": "deterministic",
                        "explanation": f"Remove the unused export '{cand['name']}' to reduce dead code and improve maintainability.",
                        "before_snippet": f"// Definition of {cand['name']} (Line {cand.get('line', '?')})",
                        "after_snippet": "// (Removed)"
                    }
                }]
            })
            
        # Assign risk_level and category
        for file_issue in self.refactors:
            filepath = file_issue.get("filepath", "")
            br = get_blast_radius(filepath)
            
            for refact in file_issue.get("refactors", []):
                issue_text = refact.get("issue", {}).get("issue", "").lower()
                source = refact.get("diff", {}).get("source", "")
                
                if "dead code" in issue_text:
                    cat = "Dead Code"
                elif "duplicate" in issue_text:
                    cat = "Duplication"
                else:
                    cat = "Structural Complexity"
                    
                if cat == "Dead Code":
                    risk = "Low"
                elif cat == "Duplication":
                    risk = "Medium"
                else:
                    if br >= 3:
                        risk = "Critical"
                    elif br > 0:
                        risk = "High"
                    else:
                        risk = "Medium"
                        
                refact["category"] = cat
                refact["risk_level"] = risk
                refact["blast_radius"] = br
            
        # 2. Executive Summary
        summary = "Analysis completed. "
        if self.api_key:
            try:
                from anthropic import Anthropic
                client = Anthropic(api_key=self.api_key)
                
                findings_summary = f"Codebase has {file_count} files, average cyclomatic complexity {avg_complexity:.1f}, {len(duplicates)} duplicated blocks, {len(cycles)} dependency cycles, and {high_conf_issues} high-confidence architectural issues flagged by the semantic layer."
                
                prompt = f"""
You are the Executive Scoring Agent. Based on the following raw metrics from our analysis pipeline, write a concise, professional 2-3 sentence executive summary of the codebase health for a CTO.

Metrics:
{findings_summary}
"""
                response = client.messages.create(
                    model="claude-3-haiku-20240307",
                    max_tokens=150,
                    temperature=0.2,
                    messages=[{"role": "user", "content": prompt}]
                )
                summary = response.content[0].text.strip()
            except Exception as e:
                summary += f"Codebase scored {score}/100 based on structural and semantic analysis."
        else:
             summary += f"Codebase scored {score}/100 based on structural and semantic analysis."

        return {
            "health_score": score,
            "executive_summary": summary,
            "ranked_issues": self.refactors,
            "metrics": self.metrics
        }
