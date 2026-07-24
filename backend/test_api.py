import requests
import json
import time
import sys

def test_repo(url):
    print(f"\n--- Testing {url} ---")
    try:
        resp = requests.post("http://localhost:8000/api/analyze", json={"github_url": url}, timeout=120)
        print("Status Code:", resp.status_code)
        if resp.status_code == 200:
            data = resp.json()
            if "job_id" in data:
                job_id = data["job_id"]
                print(f"Job started: {job_id}")
                for _ in range(60):
                    time.sleep(2)
                    res = requests.get(f"http://localhost:8000/api/jobs/{job_id}")
                    if res.status_code == 200:
                        job_data = res.json()
                        print(f"Status: {job_data['status']}")
                        if job_data["status"] == "completed":
                            print("Report Keys:", job_data["report"].keys())
                            print("Num Ranked Issues:", len(job_data["report"].get("ranked_issues", [])))
                            if len(job_data["report"].get("ranked_issues", [])) > 0:
                                sample_issue = job_data["report"]["ranked_issues"][0]
                                print("Sample File Issue filepath:", sample_issue.get("filepath"))
                                refactors = sample_issue.get("refactors", [])
                                if refactors:
                                    print("Risk Level:", refactors[0].get("risk_level"))
                                    diff = refactors[0].get("diff", {})
                                    print("Diff Source:", diff.get("source"))
                                    print("Correctness Score:", diff.get("correctness_score"))
                            return
                        elif job_data["status"] == "failed":
                            print("Job failed:", job_data.get("error"))
                            return
            else:
                print("Response JSON:", list(data.keys()))
        else:
            print("Response:", resp.text)
    except Exception as e:
        print("Error:", e)

print("Starting tests...")
test_repo("https://github.com/tiangolo/fastapi") # Happy path Python
test_repo("https://github.com/sindresorhus/is") # Happy path JS
test_repo("https://github.com/this-is-not-a-repo/invalid-url-12345") # Invalid URL
test_repo("https://github.com/adepu/private-repo") # Private repo
test_repo("https://github.com/nlohmann/json") # C++ repo
