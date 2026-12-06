import html
import json
import os
import re
from pathlib import Path

import requests

API_URL = "https://remotive.com/api/remote-jobs?category=software-dev&limit=50"
SEEN_FILE = Path("data/seen_jobs.json")
MAX_JOBS_PER_RUN = 3

def load_seen_jobs():
    if not SEEN_FILE.exists():
        return set()

    with SEEN_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    return set(str(job_id) for job_id in data)

def save_seen_jobs(seen_jobs):
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)

    with SEEN_FILE.open("w", encoding="utf-8") as file:
        json.dump(sorted(seen_jobs), file, indent=2)

def fetch_jobs():
    response = requests.get(
        API_URL,
        headers={"User-Agent": "SpiderHire Job Alert Bot"},
        timeout=30,
    )
    response.raise_for_status()

    data = response.json()
    return data.get("jobs", [])

def clean_description(description, limit=320):
    text = re.sub(r"<[^>]+>", " ", description or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()

    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "..."

    return html.escape(text or "No description provided.")

def format_job_message(job):
    title = html.escape(job.get("title") or "Untitled role")
    company = html.escape(job.get("company_name") or "Unknown company")
    category = html.escape(job.get("category") or "Remote")
    job_type = html.escape(job.get("job_type") or "Not specified")
    location = html.escape(job.get("candidate_required_location") or "Remote")
    salary = html.escape(job.get("salary") or "Not disclosed")
    posted = html.escape((job.get("publication_date") or "")[:10] or "Not specified")
    description = clean_description(job.get("description"))

    tags = job.get("tags") or []
    tag_text = ", ".join(html.escape(str(tag)) for tag in tags[:5]) or "Not specified"

    return (
        "<b>SpiderHire Job Alert</b>\n\n"
        f"<b>{title}</b>\n\n"
        f"<b>Company:</b> {company}\n"
        f"<b>Category:</b> {category}\n"
        f"<b>Type:</b> {job_type}\n"
        f"<b>Location:</b> {location}\n"
        f"<b>Salary:</b> {salary}\n"
        f"<b>Posted:</b> {posted}\n"
        f"<b>Skills/Tags:</b> {tag_text}\n\n"
        f"<b>About the role:</b>\n{description}\n\n"
        "Source: Remotive"
    )

def send_telegram_message(text, job_url=None):
    bot_token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    if job_url:
        payload["reply_markup"] = {
            "inline_keyboard": [
                [
                    {
                        "text": "Apply Now",
                        "url": job_url,
                    }
                ]
            ]
        }

    response = requests.post(url, json=payload, timeout=30)
    response.raise_for_status()

def main():
    seen_jobs = load_seen_jobs()
    jobs = fetch_jobs()

    new_jobs = []

    for job in jobs:
        job_id = str(job.get("id"))

        if job_id and job_id not in seen_jobs:
            new_jobs.append(job)

    jobs_to_send = new_jobs[:MAX_JOBS_PER_RUN]

    if not jobs_to_send:
        print("No new jobs found.")
        return

    sent_count = 0

    for job in jobs_to_send:
        message = format_job_message(job)
        send_telegram_message(message, job.get("url"))

        seen_jobs.add(str(job.get("id")))
        save_seen_jobs(seen_jobs)
        sent_count += 1

    print(f"Done. Sent {sent_count} separate job alert(s).")

if __name__ == "__main__":
    main()
