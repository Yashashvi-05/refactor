from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import tempfile
import subprocess
import os
import shutil
import uuid

from parser_agent import ParserAgent
from pattern_agent import PatternAgentLayerA, PatternAgentLayerB
from refactor_agent import RefactorAgent
from scoring_agent import ScoringAgent

app = FastAPI(title="Refactor Agent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class AnalyzeRequest(BaseModel):
    github_url: Optional[str] = None
    snippet: Optional[str] = None
    language: Optional[str] = None # For snippet formatting

class AnalyzeResponse(BaseModel):
    job_id: str
    message: str

# In-memory job tracking for MVP
jobs = {}

def process_analysis(job_id: str, request: AnalyzeRequest):
    jobs[job_id] = {"status": "processing"}
    try:
        # Create temp directory for shallow clone / snippet
        temp_dir = tempfile.mkdtemp(prefix=f"refactor_{job_id}_")
        
        try:
            if request.github_url:
                if not request.github_url.startswith("https://github.com/") or request.github_url.strip("/").count("/") < 4:
                    raise Exception("Invalid GitHub URL. Must be in the format https://github.com/owner/repo")
                
                print(f"Cloning {request.github_url} to {temp_dir}")
                # Shallow clone --depth 1
                result = subprocess.run(
                    ["git", "clone", "--depth", "1", request.github_url, temp_dir],
                    capture_output=True, text=True
                )
                if result.returncode != 0:
                    raise Exception(f"Git clone failed: {result.stderr}")
            elif request.snippet:
                ext = ".txt"
                if request.language == "python": ext = ".py"
                elif request.language in ["js", "javascript", "ts", "typescript"]: ext = ".ts"
                
                snippet_path = os.path.join(temp_dir, f"snippet{ext}")
                with open(snippet_path, "w", encoding="utf-8") as f:
                    f.write(request.snippet)
            
            # Run Analysis (Agent 1: Parser Agent)
            parser = ParserAgent()
            parsed_structure = parser.analyze_directory(temp_dir)
            
            if len(parsed_structure.files) == 0:
                raise Exception("No supported source code files (Python, JS, TS) found. Ensure the repository is valid and contains supported languages.")
            
            # Run Analysis (Agent 2: Pattern Agent - Layer A)
            pattern_layer_a = PatternAgentLayerA(parsed_structure, github_url=request.github_url, temp_dir=temp_dir)
            deterministic_metrics = pattern_layer_a.analyze()
            
            # Run Analysis (Agent 2: Pattern Agent - Layer B)
            pattern_layer_b = PatternAgentLayerB(deterministic_metrics)
            semantic_findings = pattern_layer_b.analyze()
            
            # Run Analysis (Agent 3: Refactor Agent)
            refactor_agent = RefactorAgent(semantic_findings)
            refactoring_suggestions = refactor_agent.generate_diffs()
            
            # Run Analysis (Agent 4: Scoring Agent)
            scoring_agent = ScoringAgent(parsed_structure, deterministic_metrics, semantic_findings, refactoring_suggestions)
            final_report = scoring_agent.generate_report()
                
            jobs[job_id] = {
                "status": "completed", 
                "result": final_report
            }
        finally:
            # Hard requirement: Repos must be deleted immediately
            shutil.rmtree(temp_dir, ignore_errors=True)
            print(f"Cleaned up {temp_dir}")
    except Exception as e:
        jobs[job_id] = {"status": "failed", "error": str(e)}

@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest, background_tasks: BackgroundTasks):
    """
    Accepts public GitHub URL or snippet (No auth).
    Initiates analysis pipeline in background.
    """
    if not request.github_url and not request.snippet:
        raise HTTPException(status_code=400, detail="Must provide either github_url or snippet")
    if request.github_url and request.snippet:
        raise HTTPException(status_code=400, detail="Provide only one: github_url or snippet")
    
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "pending"}
    
    background_tasks.add_task(process_analysis, job_id, request)
    return AnalyzeResponse(job_id=job_id, message="Analysis started")

@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    """
    Retrieves the status and result of the analysis job.
    """
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]

import difflib
import re
from fastapi.responses import PlainTextResponse

@app.get("/api/jobs/{job_id}/patch")
async def get_patch(job_id: str, file_idx: int = -1, refact_idx: int = -1):
    """
    Returns a .patch file containing the refactor diff(s).
    """
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
        
    job = jobs[job_id]
    if job.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Job not completed")
        
    ranked_issues = job["result"].get("ranked_issues", [])
    
    def get_relative_path(abs_path: str) -> str:
        pattern = rf"refactor_{job_id}_[^\/\\]+[\/\\](.*)"
        match = re.search(pattern, abs_path)
        if match:
            return match.group(1).replace("\\", "/")
        return abs_path.replace("\\", "/").split("/")[-1]
        
    patch_lines = []
    
    def add_patch(refact, filepath):
        rel_path = get_relative_path(filepath)
        diff_data = refact.get("diff")
        if not diff_data: return
        
        before = diff_data.get("before_snippet", "")
        after = diff_data.get("after_snippet", "")
        
        before_lines = [line + '\n' for line in before.splitlines()]
        after_lines = [line + '\n' for line in after.splitlines()]
        
        diff = list(difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
            n=3
        ))
        if diff:
            patch_lines.extend(diff)
            patch_lines.append("\n")

    if file_idx != -1 and refact_idx != -1:
        try:
            f_issue = ranked_issues[file_idx]
            refact = f_issue["refactors"][refact_idx]
            add_patch(refact, f_issue.get("filepath", ""))
        except IndexError:
            raise HTTPException(status_code=404, detail="Refactor not found")
    else:
        for f_issue in ranked_issues:
            filepath = f_issue.get("filepath", "")
            for r in f_issue.get("refactors", []):
                add_patch(r, filepath)
                
    if not patch_lines:
        patch_lines.append("No diffs generated.")
        
    patch_text = "".join(patch_lines)
    return PlainTextResponse(patch_text, media_type="text/x-patch", headers={"Content-Disposition": f"attachment; filename=refactor.patch"})
