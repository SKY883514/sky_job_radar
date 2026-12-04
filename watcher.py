import json
import os
import re
import time
import requests

SEEN_FILE = "seen_jobs.json"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

MIN_LPA = 5.0  # Rejects any explicitly listed package below 5 LPA

INCLUDE_KEYWORDS = ["full stack", "fullstack", "full-stack", "mern", "software engineer", "software developer"]
EXCLUDE_KEYWORDS = ["senior", "sr.", "staff", "principal", "lead", "manager", "director", "head of", "vp", "intern"]
LOCATION_KEYWORDS = ["hyderabad", "remote", "work from home", "work from anywhere", "anywhere"]

GREENHOUSE_COMPANIES = [
    "stripe", "vercel", "figma", "gitlab", "discord", "databricks", "cloudflare",
    "duolingo", "doordash", "plume", "redwoodsoftware", "nasuni", "truveta", "schrodinger", "backbase"
]
LEVER_COMPANIES = [
    "palantir", "netflix", "plaid", "turvo", "dunandbradstreet", "protolabs", "vendavo"
]
ASHBY_COMPANIES = [
    "openai", "notion", "ramp", "linear", "supabase", "posthog", "replit", "deel", "inovalon"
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
    res = requests.post(url, json={
        "chat_id": CHAT_ID,
        "text": msg,
        "disable_web_page_preview": True
    })
    return res.status_code == 200

def check_package(text):
    """Returns (is_allowed, package_label). Rejects explicit salaries below MIN_LPA."""
    if not text:
        return True, "Undisclosed (Tech Product Co.)"
    clean = re.sub(r"<[^>]+>", " ", text)

    # 1. Check INR LPA mentions (e.g., "6 LPA", "5-8 LPA", "4.5 lpa")
    lpa_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*lpa", clean, re.IGNORECASE)
    if lpa_matches:
        highs = [float(hi or lo) for lo, hi in lpa_matches]
        max_lpa = max(highs)
        if max_lpa < MIN_LPA:
            return False, f"₹{max_lpa} LPA (Below {MIN_LPA} LPA)"
        return True, f"₹{max_lpa:g} LPA"

    # 2. Check INR annual figures (e.g., "₹6,00,000" or "INR 700000")
    inr_matches = re.findall(r"(?:₹|rs\.?|inr)\s*(\d[\d,]{4,})", clean, re.IGNORECASE)
    if inr_matches:
        amounts = [float(x.replace(",", "")) for x in inr_matches]
        annual = max(amounts)
        if annual >= 100000:  # Ignore small monthly stipends/bonuses if annual is present
            lpa = annual / 100000.0
            if lpa < MIN_LPA:
                return False, f"₹{lpa:.1f} LPA"
            return True, f"₹{lpa:.1f} LPA"

    # 3. Check USD annual figures (e.g., "$60,000" or "$80k")
    usd_matches = re.findall(r"\$\s*(\d{2,3}(?:,\d{3})+|\d{2,3}k)", clean, re.IGNORECASE)
    if usd_matches:
        vals = []
        for m in usd_matches:
            v = float(m.lower().replace("k", "000").replace(",", ""))
            if v >= 5000:
                vals.append(v)
        if vals:
            max_usd = max(vals)
            approx_lpa = (max_usd * 84) / 100000.0
            if approx_lpa < MIN_LPA:
                return False, f"${int(max_usd):,}/yr"
            return True, f"${int(max_usd):,}/yr (~₹{approx_lpa:.0f} LPA)"

    return True, "Undisclosed (Tech Product Co.)"

def is_match(title, location):
    t = title.lower()
    loc = (location or "").lower()
    has_role = any(k in t for k in INCLUDE_KEYWORDS)
    not_senior = not any(bad in t for bad in EXCLUDE_KEYWORDS)
    right_location = any(place in loc for place in LOCATION_KEYWORDS) or any(place in t for place in LOCATION_KEYWORDS)
    return has_role and not_senior and right_location

def check_greenhouse(seen):
    hits = []
    for company in GREENHOUSE_COMPANIES:
        try:
            res = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true", timeout=10)
            if res.status_code != 200:
                continue
            for job in res.json().get("jobs", []):
                job_id = f"gh_{job['id']}"
                loc = job.get("location", {}).get("name", "")
                if job_id not in seen and is_match(job["title"], loc):
                    ok, pkg = check_package(job.get("content", ""))
                    if ok:
                        hits.append((job_id, f"🚀 {job['title']}\n🏢 {company.capitalize()}\n📍 {loc}\n💰 {pkg}\n🔗 {job['absolute_url']}"))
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
                loc = job.get("categories", {}).get("location", "")
                if job_id not in seen and is_match(job["text"], loc):
                    desc = job.get("descriptionPlain", "") + " " + str(job.get("salaryRange", ""))
                    ok, pkg = check_package(desc)
                    if ok:
                        hits.append((job_id, f"🚀 {job['text']}\n🏢 {company.capitalize()}\n📍 {loc}\n💰 {pkg}\n🔗 {job['hostedUrl']}"))
        except Exception:
            continue
    return hits

def check_ashby(seen):
    hits = []
    for company in ASHBY_COMPANIES:
        try:
            res = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{company}?includeCompensation=true", timeout=10)
            if res.status_code != 200:
                continue
            for job in res.json().get("jobs", []):
                job_id = f"ab_{job['id']}"
                loc = job.get("location", "")
                if job.get("isRemote"):
                    loc = f"{loc} (Remote)".strip()
                if job_id not in seen and is_match(job["title"], loc):
                    comp_summary = (job.get("compensation") or {}).get("compensationTierSummary", "")
                    ok, pkg = check_package(comp_summary or job.get("descriptionPlain", ""))
                    if ok:
                        hits.append((job_id, f"🚀 {job['title']}\n🏢 {company.capitalize()}\n📍 {loc}\n💰 {pkg}\n🔗 {job['jobUrl']}"))
        except Exception:
            continue
    return hits

if __name__ == "__main__":
    seen = load_seen()
    candidates = check_greenhouse(seen) + check_lever(seen) + check_ashby(seen)
    sent_count = 0

    for job_id, alert in candidates[:20]:
        if send_telegram(alert):
            seen.add(job_id)
            sent_count += 1
            time.sleep(0.3)

    save_seen(seen)
    print(f"Sent {sent_count} roles (>= {MIN_LPA} LPA). {max(0, len(candidates) - sent_count)} still queued.")
