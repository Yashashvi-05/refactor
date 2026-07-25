from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import tempfile
import subprocess
import os
import shutil
import uuid
import asyncio
import json
from fastapi.responses import StreamingResponse
from datetime import datetime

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
    allow_headers=["*", "Accept", "Cache-Control", "Connection"],
)

class AnalyzeRequest(BaseModel):
    mode: Optional[str] = None
    repo_url: Optional[str] = None
    snippet: Optional[str] = None
    dependency_graph: Dict[str, List[Any]] = Field(default_factory=dict)
    language: Optional[str] = None # For snippet formatting

class AnalyzeResponse(BaseModel):
    job_id: str
    message: str

# In-memory and disk-cached job tracking for MVP persistence
JOBS_FILE = os.path.join(tempfile.gettempdir(), "refactor_jobs_cache.json")
jobs = {}
try:
    if os.path.exists(JOBS_FILE):
        with open(JOBS_FILE, "r", encoding="utf-8") as _jf:
            jobs = json.load(_jf)
except Exception:
    jobs = {}

def save_jobs():
    try:
        with open(JOBS_FILE, "w", encoding="utf-8") as _jf:
            json.dump(jobs, _jf)
    except Exception:
        pass

def process_analysis(job_id: str, request: AnalyzeRequest):
    jobs[job_id]["status"] = "processing"
    jobs[job_id]["progress"] = "Initializing..."
    save_jobs()
    try:
        # Create temp directory for shallow clone / snippet
        temp_dir = tempfile.mkdtemp(prefix=f"refactor_{job_id}_")
        
        try:
            is_snippet = (request.mode == 'snippet') or (not request.mode and request.snippet is not None)
            parser = ParserAgent()
            
            if is_snippet and request.snippet:
                jobs[job_id]["progress"] = "Parsing snippet (Agent 1)..."
                parsed_structure = parser.parse_snippet_to_structure(request.snippet, request.language or "python")
                pattern_layer_a = PatternAgentLayerA(parsed_structure, github_url=None, temp_dir=None, snippet_content=request.snippet)
            else:
                if not request.repo_url or not request.repo_url.startswith("https://github.com/") or request.repo_url.strip("/").count("/") < 4:
                    raise Exception("Invalid GitHub URL. Must be in the format https://github.com/owner/repo")
                
                print(f"Cloning {request.repo_url} to {temp_dir}")
                # Shallow clone --depth 1
                result = subprocess.run(
                    ["git", "clone", "--depth", "1", request.repo_url, temp_dir],
                    capture_output=True, text=True
                )
                if result.returncode != 0:
                    raise Exception(f"Git clone failed: {result.stderr}")
                
                # Run Analysis (Agent 1: Parser Agent)
                jobs[job_id]["progress"] = "Parsing files (Agent 1)..."
                parsed_structure = parser.analyze_directory(temp_dir)
                print(f"[DEBUG URL-ANALYSIS] Job {job_id} discovered and parsed {len(parsed_structure.files)} files:")
                for f_struct in parsed_structure.files:
                    rel_fpath = os.path.relpath(f_struct.filepath, temp_dir).replace("\\", "/")
                    print(f"  - {rel_fpath} (classes: {len(f_struct.classes)}, functions: {len(f_struct.functions)}, imports: {len(f_struct.imports)})")
                pattern_layer_a = PatternAgentLayerA(parsed_structure, github_url=request.repo_url, temp_dir=temp_dir)
            
            if len(parsed_structure.files) == 0:
                raise Exception("No supported source code files (Python, JS, TS, Go) found. Ensure the repository is valid and contains supported languages.")
            
            # Run Analysis (Agent 2: Pattern Agent - Layer A)
            jobs[job_id]["progress"] = "Deterministic checks (Agent 2 Layer A)..."
            deterministic_metrics = pattern_layer_a.analyze()
            
            # Run Analysis (Agent 2: Pattern Agent - Layer B)
            jobs[job_id]["progress"] = "Semantic analysis (Agent 2 Layer B)..."
            pattern_layer_b = PatternAgentLayerB(deterministic_metrics)
            semantic_findings = pattern_layer_b.analyze()
            
            # Run Analysis (Agent 3: Refactor Agent)
            jobs[job_id]["progress"] = "Generating diffs (Agent 3)..."
            refactor_agent = RefactorAgent(semantic_findings)
            refactoring_suggestions = refactor_agent.generate_diffs()
            
            if is_snippet and request.snippet:
                filepath_name = parsed_structure.files[0].filepath if parsed_structure.files else "snippet"
                comp_val = pattern_layer_a._calculate_complexity(filepath_name)
                syntax_errs = parsed_structure.files[0].syntax_errors if parsed_structure.files else 0
                refactoring_suggestions.append({"filepath": "snippet", "refactors": [{"issue": {"issue": "Snippet Deterministic Math", "description": f"Complexity: {comp_val}, Syntax Errors: {syntax_errs}", "confidence": "High"}, "category": "Structural Complexity", "risk_level": "High" if comp_val > 10 else "Low", "diff": {"source": "deterministic", "explanation": "Snippet metrics evaluated.", "before_snippet": request.snippet, "after_snippet": ""}}]})

            
            # Run Analysis (Agent 4: Scoring Agent)
            jobs[job_id]["progress"] = "Finalizing risk matrix (Agent 4)..."
            scoring_agent = ScoringAgent(parsed_structure, deterministic_metrics, semantic_findings, refactoring_suggestions, temp_dir=temp_dir, snippet_content=request.snippet if is_snippet else None)
            final_report = scoring_agent.generate_report()
                
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["result"] = final_report
            save_jobs()
        finally:
            # Hard requirement: Repos must be deleted immediately
            shutil.rmtree(temp_dir, ignore_errors=True)
            print(f"Cleaned up {temp_dir}")
    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)
        save_jobs()

@app.post("/api/analyze")
async def analyze(request: AnalyzeRequest):
    """
    Accepts public GitHub URL or snippet (No auth).
    Initiates analysis pipeline in background.
    """
    if not request.repo_url and not request.snippet:
        raise HTTPException(status_code=400, detail="Must provide either repo_url or snippet")
    if request.repo_url and request.snippet:
        raise HTTPException(status_code=400, detail="Provide only one: repo_url or snippet")
    
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "pending", "repo_url": request.repo_url, "progress": "Queued", "job_id": job_id, "timestamp": datetime.now().isoformat()}
    save_jobs()
    
    # Run the synchronous analysis in a background thread so the stream can yield immediately
    asyncio.get_event_loop().run_in_executor(None, process_analysis, job_id, request)
    
    async def event_generator():
        try:
            while True:
                job = jobs.get(job_id)
                if not job:
                    yield json.dumps({"status": "failed", "error": "Job not found"}) + "\n"
                    break
                
                yield json.dumps(job) + "\n"
                
                if job.get("status") in ["completed", "failed"]:
                    break
                    
                await asyncio.sleep(1)
        except Exception as e:
            yield json.dumps({"status": "failed", "error": f"Stream exception: {str(e)}"}) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")

@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    """
    Retrieves the status and result of the analysis job.
    """
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]

@app.get("/api/jobs/history")
async def get_job_history(repo: str):
    history = []
    for jid, job in jobs.items():
        if job.get("repo_url") == repo and job.get("status") == "completed":
            try:
                score = job["result"].get("health_score", 100)
                history.append({"job_id": jid, "score": score, "timestamp": job.get("timestamp")})
            except Exception:
                pass
    history.sort(key=lambda x: x.get("timestamp", ""), reverse=False)
    return {"history": history}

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
        if diff_data.get("validation_status") == "failed": return
        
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
