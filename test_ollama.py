import urllib.request
import json

url = 'http://127.0.0.1:8000/api/chat'
prompt = """You are a strict data extraction assistant. Extract the target website URL or domain name (e.g. "bbc.com", "amazon.com", "https://xyz.com") and the core task from this text: "Check BBC.com for latest news.". Return ONLY a valid JSON object with EXACTLY two keys: "url" and "task". If no URL or domain is explicitly mentioned, set "url" to an empty string. Do not add any conversational text or markdown. Example input: "Check nike.com for new running shoes" Example output: {"url": "nike.com", "task": "find new running shoes"}"""

data = json.dumps({'message': prompt, 'context': ''}).encode('utf-8')
req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})

res = urllib.request.urlopen(req)
print(res.read().decode('utf-8'))
