import os
import requests
import json

METABASE_URL = os.environ.get("METABASE_URL")
USERNAME = os.environ.get("METABASE_USER")
PASSWORD = os.environ.get("METABASE_PASS")

res = requests.post(f"{METABASE_URL}/api/session", json={"username": USERNAME, "password": PASSWORD})
print("Login status:", res.status_code)
print("Login response:", res.text)
