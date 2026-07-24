import time
import requests
import json
import sys

API = "http://localhost:8000/api"

repos = [
    "https://github.com/pallets/flask",
    "https://github.com/expressjs/express"
]

for repo in repos:
    print(f"Testing {repo}...")
    res = requests.post(f"{API}/analyze", json={"github_url": repo})
    if res.status_code != 200:
        print(f"Failed to submit {repo}: {res.text}")
        continue
        
    job_id = res.json()["job_id"]
    print(f"Job ID: {job_id}. Polling...")
    
    while True:
        status_res = requests.get(f"{API}/jobs/{job_id}")
        data = status_res.json()
        if data["status"] == "completed":
            print(f"Success for {repo}!")
            score = data["result"]["health_score"]
            print(f"Health Score: {score}")
            print("Executive Summary:", data["result"]["executive_summary"])
            break
        elif data["status"] == "failed":
            print(f"Failed for {repo}:", data["error"])
            break
        time.sleep(2)
    print("-" * 40)
