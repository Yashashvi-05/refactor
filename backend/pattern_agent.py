import hashlib
from collections import defaultdict
from typing import List, Dict, Any

class PatternAgentLayerA:
    """
    Agent 2 (Pattern Agent) - Layer A (Deterministic)
    Calculates cyclomatic complexity, code duplication via token hashing,
    length metrics, and dependency cycles.
    """
    def __init__(self, parsed_structure):
        self.parsed_structure = parsed_structure

    def _calculate_complexity(self, filepath: str) -> int:
        """
        Calculates a rough cyclomatic complexity score by counting branching keywords.
        For MVP, this is a language-agnostic fallback to radon.
        """
        complexity = 1
        try:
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
                for mod_name, filepath in module_to_file.items():
                    if mod_name in imp and filepath != file_struct.filepath:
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

    def analyze(self) -> Dict[str, Any]:
        metrics = {
            "files": [],
            "duplicates": self._detect_duplicates(),
            "cycles": self._detect_cycles()
        }
        
        for file_struct in self.parsed_structure.files:
            comp = self._calculate_complexity(file_struct.filepath)
            length = self._calculate_length(file_struct.filepath)
            metrics["files"].append({
                "filepath": file_struct.filepath,
                "complexity": comp,
                "length": length
            })
            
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
