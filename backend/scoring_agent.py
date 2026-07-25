import os
from typing import List, Dict, Any

class ScoringAgent:
    """
    Agent 4 (Scoring Agent)
    Aggregates findings into a codebase health score, ranks by real impact, and generates an executive summary.
    """
    def __init__(self, parsed_structure, deterministic_metrics, semantic_findings, refactoring_suggestions, temp_dir=None, snippet_content=None):
        self.parsed_structure = parsed_structure
        self.metrics = deterministic_metrics
        self.semantic = semantic_findings
        self.refactors = refactoring_suggestions
        self.temp_dir = temp_dir
        self.snippet_content = snippet_content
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
                        "before_snippet": cand.get("snippet", f"// Definition of {cand['name']} (Line {cand.get('line', '?')})"),
                        "after_snippet": ""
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
            
        self._validate_all_refactors()
            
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

    def _get_file_content(self, filepath: str) -> str:
        if self.snippet_content and (filepath.startswith("snippet") or filepath == "Unknown"):
            return self.snippet_content
        if os.path.exists(filepath):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception:
                return ""
        if self.temp_dir and os.path.exists(self.temp_dir):
            rel = os.path.basename(filepath)
            for root, _, files in os.walk(self.temp_dir):
                if rel in files:
                    try:
                        with open(os.path.join(root, rel), "r", encoding="utf-8") as f:
                            return f.read()
                    except Exception:
                        pass
        return ""

    def _detect_test_suite(self) -> bool:
        if not self.temp_dir or not os.path.exists(self.temp_dir):
            return False
        for root, dirs, files in os.walk(self.temp_dir):
            if "node_modules" in root or ".git" in root or "venv" in root:
                continue
            for d in dirs:
                if d.lower() in ["test", "tests", "__tests__"]:
                    return True
            for f in files:
                if f in ["pytest.ini", "setup.cfg", "pyproject.toml"] or f.startswith("test_") or f.endswith(("_test.py", ".test.js", ".test.ts", "_test.go", ".spec.js", ".spec.ts")):
                    return True
                if f == "package.json":
                    try:
                        import json
                        with open(os.path.join(root, f), "r", encoding="utf-8") as fp:
                            data = json.load(fp)
                            if data.get("scripts", {}).get("test") and "no test specified" not in data["scripts"]["test"]:
                                return True
                    except Exception:
                        pass
        return False

    def _validate_all_refactors(self):
        has_tests = self._detect_test_suite()
        import ast
        import tempfile
        import shutil
        import subprocess
        import sys
        
        for file_issue in self.refactors:
            filepath = file_issue.get("filepath", "")
            content = self._get_file_content(filepath)
            
            for refact in file_issue.get("refactors", []):
                diff = refact.get("diff")
                if not diff or not isinstance(diff, dict):
                    continue
                before = diff.get("before_snippet", "")
                after = diff.get("after_snippet", "")
                
                # 1. In-memory syntax validation
                if not before or before not in content:
                    diff["syntax_validated"] = False
                    diff["validation_status"] = "failed"
                    diff["tests_passed"] = "no_tests_found" if not has_tests else False
                    continue
                
                patched_content = content.replace(before, after, 1)
                
                # Sanity check: prevent full-file wipe unless explicitly intended as a file deletion
                orig_len = len(content.strip())
                new_len = len(patched_content.strip())
                if orig_len > 0 and (new_len / orig_len) < 0.1:
                    explanation = str(diff.get("explanation", "")).lower()
                    desc = str(refact.get("issue", {}).get("description", "")).lower()
                    issue_title = str(refact.get("issue", {}).get("issue", "")).lower()
                    
                    del_keywords = ["delete file", "delete this file", "delete the entire file", "remove file", "remove the entire file"]
                    is_explicit_file_deletion = any(kw in explanation or kw in desc or kw in issue_title for kw in del_keywords)
                    
                    if not is_explicit_file_deletion:
                        print(f"[DEBUG TEST-SUITE] Sanity check failed for '{filepath}': patch removes >90% of file content ({orig_len} -> {new_len} bytes) without explicit full-file deletion intent.")
                        diff["syntax_validated"] = False
                        diff["validation_status"] = "failed"
                        diff["tests_passed"] = "no_tests_found" if not has_tests else False
                        continue
                        
                syntax_valid = False
                if filepath.endswith(".py") or (not filepath.endswith(('.js', '.ts', '.tsx', '.go')) and "def " in content):
                    try:
                        ast.parse(patched_content)
                        syntax_valid = True
                    except Exception:
                        syntax_valid = False
                else:
                    try:
                        from parser_agent import ParserAgent
                        pa = ParserAgent()
                        if pa.parse_string(patched_content, filepath) == 0:
                            syntax_valid = True
                        else:
                            syntax_valid = False
                    except Exception:
                        syntax_valid = False
                        
                if not syntax_valid:
                    diff["syntax_validated"] = False
                    diff["validation_status"] = "failed"
                    diff["tests_passed"] = "no_tests_found" if not has_tests else False
                    continue
                
                diff["syntax_validated"] = True
                
                # 2. Test-suite validation
                if not has_tests or not self.temp_dir or not os.path.exists(self.temp_dir):
                    diff["tests_passed"] = "no_tests_found"
                    diff["validation_status"] = "passed"
                else:
                    test_copy_dir = tempfile.mkdtemp(prefix="test_val_")
                    try:
                        shutil.copytree(self.temp_dir, test_copy_dir, dirs_exist_ok=True)
                        target_file_in_copy = None
                        norm_fp = os.path.normcase(os.path.normpath(filepath))
                        norm_temp = os.path.normcase(os.path.normpath(self.temp_dir))
                        if os.path.isabs(filepath) and norm_fp.startswith(norm_temp):
                            rel_path = os.path.relpath(filepath, self.temp_dir)
                            target_file_in_copy = os.path.join(test_copy_dir, rel_path)
                        if not target_file_in_copy or not os.path.exists(target_file_in_copy):
                            fname = os.path.basename(filepath)
                            for root, _, files in os.walk(test_copy_dir):
                                if fname in files:
                                    target_file_in_copy = os.path.join(root, fname)
                                    break
                        
                        if target_file_in_copy and os.path.exists(target_file_in_copy):
                            with open(target_file_in_copy, "w", encoding="utf-8") as f:
                                f.write(patched_content)
                                
                            print(f"\n[DEBUG TEST-SUITE] Target file written to: {target_file_in_copy}")
                            print(f"[DEBUG TEST-SUITE] Working directory (cwd): {test_copy_dir}")
                            print(f"[DEBUG TEST-SUITE] Python executable: {sys.executable}")
                            
                            # Ensure cwd is in PYTHONPATH so tests can import local modules
                            env = os.environ.copy()
                            env["PYTHONPATH"] = test_copy_dir + os.pathsep + env.get("PYTHONPATH", "")
                            
                            test_passed = False
                            res = None
                            # NOTE / ARCHITECTURAL GAP:
                            # Python test execution relies on `pytest` installed via `requirements.txt`.
                            # JS/TS (`npm test`) and Go (`go test`) execution require their own external
                            # environment toolchains (Node.js/npm and Go SDK) pre-installed on the host container.
                            # If these toolchains are missing in production, non-Python test validation will fail safely.
                            if filepath.endswith(".py") or "test" in filepath.lower():
                                cmd = [sys.executable, "-m", "pytest", "-vv"]
                                print(f"[DEBUG TEST-SUITE] Executing command: {' '.join(cmd)}")
                                res = subprocess.run(cmd, cwd=test_copy_dir, capture_output=True, text=True, timeout=15, env=env)
                            elif filepath.endswith((".js", ".ts", ".tsx")):
                                cmd = ["npm", "test"]
                                print(f"[DEBUG TEST-SUITE] Executing command: {' '.join(cmd)}")
                                res = subprocess.run(cmd, cwd=test_copy_dir, capture_output=True, text=True, timeout=20, shell=True, env=env)
                            elif filepath.endswith(".go"):
                                cmd = ["go", "test", "-v", "./..."]
                                print(f"[DEBUG TEST-SUITE] Executing command: {' '.join(cmd)}")
                                res = subprocess.run(cmd, cwd=test_copy_dir, capture_output=True, text=True, timeout=15, env=env)
                            else:
                                cmd = [sys.executable, "-m", "pytest", "-vv"]
                                print(f"[DEBUG TEST-SUITE] Executing command: {' '.join(cmd)}")
                                res = subprocess.run(cmd, cwd=test_copy_dir, capture_output=True, text=True, timeout=15, env=env)
                                
                            if res:
                                print(f"[DEBUG TEST-SUITE] Return code: {res.returncode}")
                                print(f"[DEBUG TEST-SUITE] STDOUT:\n{res.stdout}")
                                print(f"[DEBUG TEST-SUITE] STDERR:\n{res.stderr}")
                                test_passed = (res.returncode == 0)
                            else:
                                print("[DEBUG TEST-SUITE] Subprocess did not return a result.")
                                
                            if test_passed:
                                diff["tests_passed"] = True
                                diff["validation_status"] = "passed"
                            else:
                                diff["tests_passed"] = False
                                diff["validation_status"] = "failed"
                        else:
                            print(f"[DEBUG TEST-SUITE] Failed to locate target file in test copy: {filepath}")
                            diff["tests_passed"] = "no_tests_found"
                            diff["validation_status"] = "passed"
                    except Exception as e:
                        print(f"[DEBUG TEST-SUITE] Exception occurred during test validation: {e}")
                        diff["tests_passed"] = False
                        diff["validation_status"] = "failed"
                    finally:
                        shutil.rmtree(test_copy_dir, ignore_errors=True)

