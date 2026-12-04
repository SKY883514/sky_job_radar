import json
import os
import time
import requests

SEEN_FILE = "seen_jobs.json"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

INCLUDE_KEYWORDS = ["full stack", "fullstack", "full-stack", "mern", "software engineer"]
EXCLUDE_KEYWORDS = ["senior", "sr.", "staff", "principal", "lead", "manager", "director", "head of", "vp", "intern"]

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
    return res.status_code == 200

def is_match(title):
    t = title.lower()
    has_role = any(k in t for k in INCLUDE_KEYWORDS)
    not_senior = not any(bad in t for bad in EXCLUDE_KEYWORDS)
    return has_role and not_senior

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
                    loc = job.get("location", {}).get("name", "Global / Remote")
                    hits.append((job_id, f"🚀 {job['title']}\n🏢 {company.capitalize()}\n📍 {loc}\n🔗 {job['absolute_url']}"))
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
                    loc = job.get("categories", {}).get("location", "Global / Remote")
                    hits.append((job_id, f"🚀 {job['text']}\n🏢 {company.capitalize()}\n📍 {loc}\n🔗 {job['hostedUrl']}"))
        except Exception:
            continue
    return hits

if __name__ == "__main__":
    seen = load_seen()
    candidates = check_greenhouse(seen) + check_lever(seen)
    sent_count = 0

    for job_id, alert in candidates[:20]:  # Sends up to 20 per run; remaining stay queued for next run
        if send_telegram(alert):
            seen.add(job_id)
            sent_count += 1
            time.sleep(0.3)

    save_seen(seen)
    print(f"Sent {sent_count} roles. {max(0, len(candidates) - sent_count)} matching roles still queued for upcoming runs.")
