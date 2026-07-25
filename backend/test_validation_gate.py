import os
import shutil
import tempfile
import json
from scoring_agent import ScoringAgent

def run_verification():
    print("="*70)
    print("VERIFICATION SUITE: IN-MEMORY SYNTAX & TEST-SUITE VALIDATION GATE")
    print("="*70)
    
    # 1. Create temporary repo with a test suite
    temp_repo = tempfile.mkdtemp(prefix="repo_val_test_")
    try:
        # Create real code file
        main_py = os.path.join(temp_repo, "main.py")
        with open(main_py, "w", encoding="utf-8") as f:
            f.write("def add(a, b):\n    return a + b\n\ndef UnusedFunction():\n    pass\n")
            
        # Create real test file (test suite)
        test_py = os.path.join(temp_repo, "test_main.py")
        with open(test_py, "w", encoding="utf-8") as f:
            f.write("from main import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")
            
        print(f"\n[+] Created mock repository at {temp_repo} with pytest test suite.")
        
        # 2. Setup test refactoring suggestions
        refactoring_suggestions = [
            {
                "filepath": main_py,
                "refactors": [
                    # CASE A: The literal broken // patch that failed previously
                    {
                        "issue": {
                            "issue": "Dead Code: Unused Export 'AnalyzeResponse'",
                            "description": "The exported entity 'AnalyzeResponse' is never imported or used.",
                            "confidence": "High"
                        },
                        "diff": {
                            "source": "deterministic",
                            "explanation": "Remove the unused export 'AnalyzeResponse'.",
                            "before_snippet": "// Definition of AnalyzeResponse (Line 37)",
                            "after_snippet": "// (Removed)"
                        }
                    },
                    # CASE B: Valid AI Refactor that passes syntax validation AND pytest test suite
                    {
                        "issue": {
                            "issue": "Documentation and Formatting",
                            "description": "Add docstring to add function.",
                            "confidence": "High"
                        },
                        "diff": {
                            "source": "ai",
                            "explanation": "Add docstring and refactor add function.",
                            "before_snippet": "def add(a, b):\n    return a + b",
                            "after_snippet": "def add(a, b):\n    \"\"\"Adds two numbers.\"\"\"\n    return a + b"
                        }
                    }
                ]
            }
        ]
        
        # 3. Instantiate ScoringAgent and run validation gate
        class MockStructure:
            files = []
        
        agent = ScoringAgent(
            parsed_structure=MockStructure(),
            deterministic_metrics={"files": []},
            semantic_findings=[],
            refactoring_suggestions=refactoring_suggestions,
            temp_dir=temp_repo
        )
        
        print("[+] Running _validate_all_refactors()...\n")
        agent._validate_all_refactors()
        
        # 4. Print results demonstrating both pass case and fail-safely case
        results = agent.refactors[0]["refactors"]
        
        print("--- RESULT FOR CASE A (Broken '//' Patch) ---")
        diff_a = results[0]["diff"]
        print(f"Proposed Diff:\n  before: {diff_a['before_snippet']}\n  after:  {diff_a['after_snippet']}")
        print(f"Syntax Validated : {diff_a.get('syntax_validated')}")
        print(f"Tests Passed     : {diff_a.get('tests_passed')}")
        print(f"Validation Status: {diff_a.get('validation_status')}")
        if diff_a.get("validation_status") == "failed":
            print("👉 UI BEHAVIOR: Download button & diff withheld. Displays honest fallback message:")
            print("   \"⚠️ Validation Failed: An automated fix could not be reliably generated for this finding. Manual review is recommended.\"")
        else:
            print("❌ ERROR: Broken patch was not stopped!")

        print("\n--- RESULT FOR CASE B (Valid AI Refactor with Unit Tests) ---")
        diff_b = results[1]["diff"]
        print(f"Proposed Diff:\n  before: {diff_b['before_snippet']}\n  after:  {diff_b['after_snippet'].replace(chr(10), chr(10)+'          ')}")
        print(f"Syntax Validated : {diff_b.get('syntax_validated')}")
        print(f"Tests Passed     : {diff_b.get('tests_passed')}")
        print(f"Validation Status: {diff_b.get('validation_status')}")
        if diff_b.get("validation_status") == "passed":
            print("👉 UI BEHAVIOR: Displays download button & permanent AI distinction banner:")
            print("   \"🤖 AI-generated — syntax validated, tests passed. Review before applying.\"")
        else:
            print("❌ ERROR: Valid patch failed validation!")
            
    finally:
        shutil.rmtree(temp_repo, ignore_errors=True)
        print("\n[+] Cleaned up temporary test repository.")
        print("="*70)

if __name__ == "__main__":
    run_verification()
