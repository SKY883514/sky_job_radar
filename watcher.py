import json
import os
import requests

SEEN_FILE = "seen_jobs.json"
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()

KEYWORDS = ["full stack", "fullstack", "full-stack", "mern", "software engineer"]

# Top global tech companies using Greenhouse & Lever (we can expand this list later!)
GREENHOUSE_COMPANIES = [
    "stripe", "vercel", "figma", "gitlab", "discord", "databricks", 
    "anthropic", "openai", "coinbase", "airbnb", "cloudflare", "duolingo"
]
LEVER_COMPANIES = [
    "palantir", "netflix", "plaid", "shieldai", "weride", "mistral"
]

def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r") as f:
            return set(json.load(f))
    return set()

def save_seen(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(seen), f)

def send_telegram(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    clean_msg = msg.replace("*", "").replace("`", "")
    res = requests.post(url, json={
        "chat_id": CHAT_ID,
        "text": clean_msg,
        "disable_web_page_preview": True
    })
    print(f"Telegram status: {res.status_code} | {res.text}")

def is_match(title):
    t = title.lower()
    return any(k in t for k in KEYWORDS)

def check_greenhouse(seen):
    hits = []
    for company in GREENHOUSE_COMPANIES:
        try:
            res = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs", timeout=10)
            if res.status_code != 200:
                continue
            for job in res.json().get("jobs", []):
                job_id = f"gh_{job['id']}"
                if job_id not in seen and is_match(job["title"]):
                    seen.add(job_id)
                    loc = job.get("location", {}).get("name", "Global / Remote")
                    hits.append(f"🚀 *{job['title']}*\n🏢 {company.capitalize()}\n📍 {loc}\n🔗 [Apply Now]({job['absolute_url']})")
        except Exception:
            continue
    return hits

def check_lever(seen):
    hits = []
    for company in LEVER_COMPANIES:
        try:
            res = requests.get(f"https://api.lever.co/v0/postings/{company}?mode=json", timeout=10)
            if res.status_code != 200:
                continue
            for job in res.json():
                job_id = f"lv_{job['id']}"
                if job_id not in seen and is_match(job["text"]):
                    seen.add(job_id)
                    loc = job.get("categories", {}).get("location", "Global / Remote")
                    hits.append(f"🚀 *{job['text']}*\n🏢 {company.capitalize()}\n📍 {loc}\n🔗 [Apply Now]({job['hostedUrl']})")
        except Exception:
            continue
    return hits

if __name__ == "__main__":
    seen = load_seen()
    alerts = check_greenhouse(seen) + check_lever(seen)
    for alert in alerts[:15]:  # Caps initial burst to 15 alerts so Telegram doesn't rate-limit
        send_telegram(alert)
    save_seen(seen)
    print(f"Scan complete. Found {len(alerts)} new roles.")
