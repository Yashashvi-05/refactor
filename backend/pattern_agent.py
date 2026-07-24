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
