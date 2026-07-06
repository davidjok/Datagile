import requests
import time

for _ in range(20):
    try:
        if requests.get("http://127.0.0.1:3002/api/health").status_code == 200:
            print("✅ Metabase is ready!")
            break
    except:
        pass
    time.sleep(3)
