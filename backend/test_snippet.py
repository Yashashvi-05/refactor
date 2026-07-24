import requests
import json
import time

url = "http://localhost:8000/api/analyze"
payload = {
    "snippet": "def test():\n    print('hello world')",
    "language": "python"
}
headers = {'Content-Type': 'application/json'}

response = requests.post(url, json=payload, stream=True)
for chunk in response.iter_lines():
    if chunk:
        print(chunk.decode('utf-8'))
