import json
import os
import re
import time
import requests

SEEN_FILE = "seen_jobs.json"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

MIN_LPA = 5.0  # Rejects any explicitly listed package below 5 LPA

# Strict Full Stack keywords only
INCLUDE_KEYWORDS = ["full stack", "fullstack", "full-stack", "mern", "mean stack"]
EXCLUDE_KEYWORDS = ["senior", "sr.", "staff", "principal", "lead", "manager", "director", "head of", "vp", "intern"]
LOCATION_KEYWORDS = ["hyderabad", "remote", "work from home", "work from anywhere", "anywhere", "worldwide"]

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

    lpa_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*lpa", clean, re.IGNORECASE)
    if lpa_matches:
        max_lpa = max(float(hi or lo) for lo, hi in lpa_matches)
        if max_lpa < MIN_LPA:
            return False, f"₹{max_lpa} LPA"
        return True, f"₹{max_lpa:g} LPA"

    inr_matches = re.findall(r"(?:₹|rs\.?|inr)\s*(\d[\d,]{4,})", clean, re.IGNORECASE)
    if inr_matches:
        annual = max(float(x.replace(",", "")) for x in inr_matches)
        if annual >= 100000:
            lpa = annual / 100000.0
            if lpa < MIN_LPA:
                return False, f"₹{lpa:.1f} LPA"
            return True, f"₹{lpa:.1f} LPA"

    usd_matches = re.findall(r"\$\s*(\d{2,3}(?:,\d{3})+|\d{2,3}k)", clean, re.IGNORECASE)
    if usd_matches:
        vals = [float(m.lower().replace("k", "000").replace(",", "")) for m in usd_matches]
        vals = [v for v in vals if v >= 5000]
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

def check_remoteok(seen):
    hits = []
    try:
        res = requests.get("https://remoteok.com/api?tag=full-stack", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if res.status_code == 200:
            for job in res.json()[1:]:  # First element is API legal metadata
                job_id = f"rok_{job.get('id')}"
                title = job.get("position", "")
                loc = job.get("location") or "Remote (Global)"
                if job_id not in seen and is_match(title, loc):
                    sal_min = job.get("salary_min") or 0
                    sal_max = job.get("salary_max") or 0
                    if sal_max and (sal_max * 84) / 100000.0 < MIN_LPA:
                        continue
                    pkg = f"${int(sal_min):,} - ${int(sal_max):,}/yr" if sal_max else "Undisclosed (Global Remote)"
                    hits.append((job_id, f"🚀 {title}\n🏢 {job.get('company', 'Remote Co.')}\n📍 {loc}\n💰 {pkg}\n🔗 {job.get('url', '')}"))
    except Exception:
        pass
    return hits

if __name__ == "__main__":
    seen = load_seen()
    candidates = check_greenhouse(seen) + check_lever(seen) + check_ashby(seen) + check_remoteok(seen)
    sent_count = 0

    for job_id, alert in candidates[:20]:
        if send_telegram(alert):
            seen.add(job_id)
            sent_count += 1
            time.sleep(0.3)

    save_seen(seen)
    print(f"Sent {sent_count} Full Stack roles (>= {MIN_LPA} LPA). {max(0, len(candidates) - sent_count)} still queued.")
