import os
import json
from typing import List, Dict, Any

class RefactorAgent:
    """
    Agent 3 (Refactor Agent)
    Generates real before/after code diffs for actionable findings with plain-language explanations.
    """
    def __init__(self, semantic_findings: List[Dict[str, Any]]):
        self.findings = semantic_findings
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    def generate_diffs(self) -> List[Dict[str, Any]]:
        refactored_results = []
        
        if not self.api_key:
            return [{"error": "ANTHROPIC_API_KEY not configured. Refactor generation skipped."}]
            
        try:
            from anthropic import Anthropic
            client = Anthropic(api_key=self.api_key)
        except ImportError:
            return [{"error": "Anthropic library not installed."}]
            
        # Iterate over files and their findings
        for file_data in self.findings:
            filepath = file_data.get("filepath")
            issues = file_data.get("findings", [])
            
            if not issues:
                continue
                
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception:
                continue
                
            # Truncate content to avoid excessive LLM costs
            if len(content) > 10000:
                content = content[:10000] + "\n...[TRUNCATED FOR COST CONTROL]"
                
            file_refactors = []
            
            # Cost control: only process the highest confidence issue per file
            high_confidence_issues = [issue for issue in issues if issue.get("confidence", "").lower() == "high"]
            target_issue = high_confidence_issues[0] if high_confidence_issues else issues[0]

            prompt = f"""
You are Agent 3 (Refactor Agent). 
I will provide you with a source code file and a specific architectural issue found in it.
You must generate a real before/after code diff that addresses this issue.
NEVER use synthetic examples. Only use the actual provided code.

Issue: {target_issue.get('issue')}
Description: {target_issue.get('description')}

Source Code:
```
{content}
```

Respond with a JSON object containing:
- "explanation": plain-language explanation of what is changing and why
- "before_snippet": The exact lines of code before the change
- "after_snippet": The exact lines of code after the change

Return ONLY the raw JSON object.
"""
            try:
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
                    
                diff_data = json.loads(response_text.strip())
                diff_data["source"] = "llm"
                
                # Combine the issue with the proposed diff
                file_refactors.append({
                    "issue": target_issue,
                    "diff": diff_data
                })
                
                refactored_results.append({
                    "filepath": filepath,
                    "refactors": file_refactors
                })
            except Exception as e:
                refactored_results.append({
                    "filepath": filepath,
                    "error": f"Refactor generation failed gracefully: {str(e)}"
                })
                
        return refactored_results
