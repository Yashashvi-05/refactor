import hashlib
from collections import defaultdict
from typing import List, Dict, Any
import os
import urllib.request
import urllib.error
import json
from datetime import datetime, timedelta
import re

class PatternAgentLayerA:
    """
    Agent 2 (Pattern Agent) - Layer A (Deterministic)
    Calculates cyclomatic complexity, code duplication via token hashing,
    length metrics, dependency cycles, and Hotspot Analysis.
    """
    def __init__(self, parsed_structure, github_url: str = None, temp_dir: str = None, snippet_content: str = None):
        self.parsed_structure = parsed_structure
        self.github_url = github_url
        self.temp_dir = temp_dir
        self.snippet_content = snippet_content

    def _calculate_complexity(self, filepath: str) -> int:
        """
        Calculates a rough cyclomatic complexity score by counting branching keywords.
        For MVP, this is a language-agnostic fallback to radon.
        """
        complexity = 1
        try:
            if self.snippet_content and filepath.startswith("snippet"):
                content = self.snippet_content
            else:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
            # Language-agnostic branching keywords
            for keyword in ['if ', 'for ', 'while ', 'catch ', 'elif ', 'switch ', 'case ', '||', '&&', 'and ', 'or ']:
                complexity += content.count(keyword)
        except Exception:
            pass
        return complexity
        
    def _calculate_length(self, filepath: str) -> int:
        try:
            if self.snippet_content and filepath.startswith("snippet"):
                return len(self.snippet_content.splitlines())
            with open(filepath, 'r', encoding='utf-8') as f:
                return len(f.readlines())
        except Exception:
            return 0

    def _detect_duplicates(self) -> List[Dict]:
        """
        Token hashing on 5-line sliding windows, ignoring whitespace.
        """
        hashes = defaultdict(list)
        duplicates = []
        
        for file_struct in self.parsed_structure.files:
            try:
                if self.snippet_content and file_struct.filepath.startswith("snippet"):
                    lines = [l + "\n" for l in self.snippet_content.splitlines()]
                else:
                    with open(file_struct.filepath, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                    
                for i in range(len(lines) - 5):
                    # Create a normalized chunk (remove spaces/newlines)
                    chunk = "".join(lines[i:i+5]).replace(" ", "").replace("\n", "").replace("\t", "")
                    if len(chunk) > 30: # Ignore very short unmeaningful chunks
                        chunk_hash = hashlib.md5(chunk.encode('utf-8')).hexdigest()
                        hashes[chunk_hash].append((file_struct.filepath, i+1))
            except Exception:
                continue
                
        for h, locations in hashes.items():
            if len(locations) > 1:
                # Group by file to ensure we are finding duplication across different places/files
                unique_files = set([loc[0] for loc in locations])
                if len(unique_files) > 1:
                    duplicates.append({
                        "hash": h,
                        "locations": locations
                    })
        return duplicates[:10] # Cap to top 10 for MVP payload size

    def _detect_cycles(self) -> List[List[str]]:
        """
        Detects cycles in the import graph.
        """
        module_to_file = {}
        for file_struct in self.parsed_structure.files:
            # Simplistic module resolution: base filename without extension
            basename = file_struct.filepath.split('/')[-1].split('\\')[-1].split('.')[0]
            module_to_file[basename] = file_struct.filepath
            
        graph = defaultdict(list)
        for file_struct in self.parsed_structure.files:
            for imp in file_struct.imports:
                statement = imp.get("statement", "") if isinstance(imp, dict) else imp
                for mod_name, filepath in module_to_file.items():
                    if mod_name in statement and filepath != file_struct.filepath:
                        graph[file_struct.filepath].append(filepath)
                        
        cycles = []
        def dfs(node, path, visited):
            if node in path:
                cycle_start = path.index(node)
                cycle = path[cycle_start:] + [node]
                # Canonicalize to avoid duplicates (e.g. A->B->A and B->A->B)
                canon = tuple(sorted(cycle[:-1]))
                if canon not in [tuple(sorted(c[:-1])) for c in cycles]:
                    cycles.append(cycle)
                return
            if node in visited:
                return
                
            visited.add(node)
            path.append(node)
            for neighbor in graph.get(node, []):
                dfs(neighbor, path, visited)
            path.pop()

        visited = set()
        for node in graph.keys():
            if node not in visited:
                dfs(node, [], visited)
                
        return cycles

    def _detect_deletion_candidates(self) -> List[Dict]:
        if self.snippet_content:
            return []
        import re
        deletion_candidates = []
        all_exports = []
        
        for file_struct in self.parsed_structure.files:
            for exp in getattr(file_struct, 'exports', []):
                all_exports.append({
                    "name": exp["name"],
                    "line": exp["line"],
                    "filepath": file_struct.filepath
                })
                
        file_contents = {}
        for file_struct in self.parsed_structure.files:
            try:
                with open(file_struct.filepath, 'r', encoding='utf-8') as f:
                    file_contents[file_struct.filepath] = f.read()
            except Exception:
                pass
                
        for exp in all_exports:
            name = exp["name"]
            # Exclude very common entrypoints, configs, hooks, or dunders
            if name in ['main', 'index', 'App', 'config', 'default'] or name.startswith('__') or name.startswith('use'):
                continue
                
            pattern = re.compile(rf'\b{name}\b')
            usage_count = 0
            
            for filepath, content in file_contents.items():
                matches = len(pattern.findall(content))
                usage_count += matches
                
            # usage_count == 1 means it is only seen at its own definition line!
            if usage_count <= 1:
                rel_path = os.path.relpath(exp["filepath"], self.temp_dir).replace("\\", "/") if getattr(self, 'temp_dir', None) else exp["filepath"]
                deletion_candidates.append({
                    "name": name,
                    "filepath": rel_path,
                    "line": exp["line"]
                })
                
        return deletion_candidates

    def _extract_repo_info(self):
        if not self.github_url: return None, None
        parts = self.github_url.strip("/").split("/")
        if len(parts) >= 5:
            return parts[3], parts[4].replace(".git", "")
        return None, None

    def _fetch_git_history(self, owner: str, repo: str, rel_path: str):
        ninety_days_ago = (datetime.utcnow() - timedelta(days=90)).isoformat() + "Z"
        url = f"https://api.github.com/repos/{owner}/{repo}/commits?path={rel_path}&since={ninety_days_ago}"
        
        headers = {"User-Agent": "Refactor-Agent"}
        req = urllib.request.Request(url, headers=headers)
        
        try:
            with urllib.request.urlopen(req) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError:
            # Graceful degradation on 403 Rate Limit or 404 Not Found
            return None

    def _analyze_hotspot(self, commits: list):
        if not commits:
            return None
            
        commit_count = len(commits)
        authors = set()
        for c in commits:
            author_info = c.get("commit", {}).get("author", {})
            authors.add(author_info.get("email") or author_info.get("name") or "unknown")
            
        oldest_commit = commits[-1]
        original_author = oldest_commit.get("commit", {}).get("author", {}).get("email") or oldest_commit.get("commit", {}).get("author", {}).get("name") or "unknown"
        
        recent_count = max(1, commit_count // 4)
        recent_commits = commits[:recent_count]
        
        original_author_active = any(
            (c.get("commit", {}).get("author", {}).get("email") or c.get("commit", {}).get("author", {}).get("name") or "unknown") == original_author 
            for c in recent_commits
        )
        
        return {
            "commit_count": commit_count,
            "distinct_authors": len(authors),
            "original_author_active": original_author_active
        }

    def _format_dependency_graph(self) -> Dict[str, List[Dict]]:
        graph = {}
        for file_struct in self.parsed_structure.files:
            rel_path = os.path.relpath(file_struct.filepath, self.temp_dir).replace("\\", "/") if getattr(self, 'temp_dir', None) else file_struct.filepath
            graph[rel_path] = file_struct.imports
        return graph

    def _check_fitness_rules(self) -> List[Dict[str, Any]]:
        violations = []
        rules = []
        if self.temp_dir:
            rules_path = os.path.join(self.temp_dir, ".fitness_rules")
            if os.path.exists(rules_path):
                try:
                    with open(rules_path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line or line.startswith("#"): continue
                            match = re.match(r"^(.*?)\s+must not import\s+(.*?)$", line, re.IGNORECASE)
                            if match:
                                rules.append({"source": match.group(1).strip(), "target": match.group(2).strip(), "text": line})
                except Exception:
                    pass
        if not rules:
            rules = [
                {"source": "domain", "target": "infrastructure", "text": "domain must not import infrastructure"},
                {"source": "models", "target": "views", "text": "models must not import views"}
            ]
            
        for rule in rules:
            for file_struct in self.parsed_structure.files:
                if rule["source"] in file_struct.filepath.replace("\\", "/"):
                    for imp in file_struct.imports:
                        stmt = imp.get("statement", "") if isinstance(imp, dict) else str(imp)
                        if rule["target"] in stmt:
                            violations.append({
                                "violation": f"{rule['text']} (in {file_struct.filepath})",
                                "filepath": file_struct.filepath,
                                "line": imp.get("line", "?") if isinstance(imp, dict) else "?",
                                "statement": stmt
                            })
        return violations

    def analyze(self) -> Dict[str, Any]:
        metrics = {
            "files": [],
            "duplicates": self._detect_duplicates(),
            "cycles": self._detect_cycles(),
            "deletion_candidates": self._detect_deletion_candidates(),
            "dependency_graph": self._format_dependency_graph(),
            "fitness_violations": self._check_fitness_rules()
        }
        
        owner, repo = self._extract_repo_info()
        
        for file_struct in self.parsed_structure.files:
            comp = self._calculate_complexity(file_struct.filepath)
            length = self._calculate_length(file_struct.filepath)
            
            file_metric = {
                "filepath": file_struct.filepath,
                "complexity": comp,
                "length": length
            }
            
            if comp > 10 and owner and repo and self.temp_dir:
                rel_path = os.path.relpath(file_struct.filepath, self.temp_dir).replace("\\", "/")
                commits = self._fetch_git_history(owner, repo, rel_path)
                if commits is not None:
                    hotspot_data = self._analyze_hotspot(commits)
                    if hotspot_data:
                        file_metric["hotspot"] = hotspot_data
                        
                        if comp > 10 and hotspot_data["commit_count"] > 5 and not hotspot_data["original_author_active"]:
                            file_metric["risk_tag"] = "Knowledge Vacuum"
                            
            metrics["files"].append(file_metric)
            
        return metrics

import os
import json

class PatternAgentLayerB:
    """
    Agent 2 (Pattern Agent) - Layer B (LLM-assisted)
    Runs only on top-flagged subset from Layer A to control costs.
    """
    def __init__(self, layer_a_metrics):
        self.metrics = layer_a_metrics
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        
    def _select_flagged_files(self, max_files=2) -> List[str]:
        files = self.metrics.get("files", [])
        # Sort by complexity and length descending
        sorted_files = sorted(files, key=lambda x: (x.get("complexity", 0), x.get("length", 0)), reverse=True)
        return [f["filepath"] for f in sorted_files[:max_files]]

    def analyze(self) -> List[Dict[str, Any]]:
        flagged_files = self._select_flagged_files(max_files=2)
        llm_findings = []
        
        if not flagged_files:
            return []
            
        if not self.api_key:
            # Data Integrity Rule: Never fabricate findings.
            return [{"error": "ANTHROPIC_API_KEY not configured. Semantic scan skipped gracefully."}]
            
        try:
            from anthropic import Anthropic
            client = Anthropic(api_key=self.api_key)
        except ImportError:
            return [{"error": "Anthropic library not installed."}]
        
        for filepath in flagged_files:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                    
                if len(content) > 15000:
                    content = content[:15000] + "\n...[TRUNCATED FOR COST CONTROL]"

                prompt = f"""
Analyze the following code for:
1. God classes
2. Misleading names
3. Architectural leaks

Code:
```
{content}
```

You MUST output your response as a JSON array of objects.
Each object must have:
- "issue": a short title
- "description": plain-language explanation
- "confidence": a string like "High", "Medium", or "Low"
- "counter_consideration": why this pattern might be intentional or acceptable in this context.

Return ONLY the raw JSON array.
"""
                response = client.messages.create(
                    model="claude-3-haiku-20240307",
                    max_tokens=1024,
                    temperature=0.2,
                    messages=[{"role": "user", "content": prompt}]
                )
                
                response_text = response.content[0].text
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0]
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0]
                    
                findings = json.loads(response_text)
                llm_findings.append({
                    "filepath": filepath,
                    "findings": findings
                })
            except Exception as e:
                # Graceful failure when API cap is hit or other error
                llm_findings.append({
                    "filepath": filepath,
                    "error": f"LLM Analysis failed gracefully: {str(e)}"
                })
                 
        return llm_findings
