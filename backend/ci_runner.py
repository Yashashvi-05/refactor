import sys
import argparse
import os
from parser_agent import ParserAgent
from pattern_agent import PatternAgentLayerA

def run_ci(repo_path: str):
    print(f"Running CI on {repo_path}")
    parser = ParserAgent()
    parsed_structure = parser.analyze_directory(repo_path)
    
    if len(parsed_structure.files) == 0:
        print("No supported files found.")
        sys.exit(0)
        
    pattern_layer_a = PatternAgentLayerA(parsed_structure, github_url=None, temp_dir=repo_path)
    metrics = pattern_layer_a.analyze()
    
    failed = False
    
    # 1. Check complexity
    for f in metrics.get("files", []):
        if f.get("complexity", 0) > 15:
            print(f"FAILED: Complexity > 15 in {f['filepath']}")
            failed = True
            
    # 2. Check cycles
    cycles = metrics.get("cycles", [])
    if cycles:
        for c in cycles:
            print(f"FAILED: Dependency Cycle Detected: {' -> '.join(c)}")
            failed = True
            
    # 3. Check fitness rules
    violations = metrics.get("fitness_violations", [])
    if violations:
        for v in violations:
            print(f"FAILED: Architectural Violation: {v.get('violation', str(v))}")
            failed = True
            
    if failed:
        print("CI build failed due to code health violations.")
        sys.exit(1)
    else:
        print("CI build passed.")
        sys.exit(0)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("repo_path", help="Path to the repository to analyze", nargs="?", default=".")
    args = parser.parse_args()
    run_ci(args.repo_path)
