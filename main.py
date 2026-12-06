import os
import json
import re
import html
import requests
from PIL import Image, ImageDraw, ImageFont

BOT_TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or "").strip()
CHANNEL_ID = (os.getenv("TELEGRAM_CHANNEL_ID") or os.getenv("TELEGRAM_CHAT_ID") or os.getenv("CHANNEL_ID") or os.getenv("CHAT_ID") or "").strip()

SEEN_FILE = "seen_jobs.json"
MAX_POSTS_PER_RUN = 5

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def load_seen_jobs():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_seen_jobs(seen_jobs):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(seen_jobs)), f, indent=2)

def fetch_jobs():
    url = "https://remoteok.com/api"
    headers = {"User-Agent": "Mozilla/5.0 SpiderHireBot/1.0"}

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    data = response.json()

    jobs = []

    for item in data:
        if not isinstance(item, dict):
            continue

        title = item.get("position") or item.get("title")
        company = item.get("company")
        job_url = item.get("url") or item.get("apply_url")

        if not title or not company or not job_url:
            continue

        salary_min = item.get("salary_min")
        salary_max = item.get("salary_max")

        if salary_min and salary_max:
            salary = f"${int(salary_min):,} - ${int(salary_max):,}"
        elif salary_min:
            salary = f"${int(salary_min):,}+"
        elif salary_max:
            salary = f"Up to ${int(salary_max):,}"
        else:
            salary = "Not specified"

        jobs.append({
            "id": str(item.get("id") or job_url),
            "title": title,
            "company": company,
            "location": item.get("location") or "Remote",
            "salary": salary,
            "url": job_url,
            "tags": item.get("tags") or [],
            "description": item.get("description") or ""
        })

    return jobs

def clean_hashtag(tag):
    tag = re.sub(r"[^a-zA-Z0-9]", "", str(tag))
    if not tag:
        return None
    return "#" + tag[:30]

def make_hashtags(job):
    tags = ["#SpiderHire", "#RemoteJobs", "#Hiring", "#Jobs"]

    for tag in job.get("tags", [])[:5]:
        cleaned = clean_hashtag(tag)
        if cleaned and cleaned not in tags:
            tags.append(cleaned)

    text = f"{job['title']} {job['company']} {job['location']}".lower()

    if "developer" in text or "engineer" in text or "software" in text:
        tags.append("#TechJobs")
    if "design" in text:
        tags.append("#DesignJobs")
    if "marketing" in text:
        tags.append("#MarketingJobs")
    if "data" in text:
        tags.append("#DataJobs")

    return " ".join(tags[:10])

def wrap_text(draw, text, font, max_width):
    words = str(text).split()
    lines = []
    current = ""

    for word in words:
        test = f"{current} {word}".strip()
        box = draw.textbbox((0, 0), test, font=font)
        width = box[2] - box[0]

        if width <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines[:3]

def get_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def create_job_image(job):
    width, height = 1200, 630
    img = Image.new("RGB", (width, height), (4, 10, 32))
    draw = ImageDraw.Draw(img)

    draw.rectangle((0, 0, width, 18), fill=(255, 190, 40))
    draw.ellipse((880, -180, 1320, 260), fill=(10, 35, 90))
    draw.ellipse((-160, 420, 260, 840), fill=(8, 28, 75))

    brand_font = get_font(FONT_BOLD, 34)
    title_font = get_font(FONT_BOLD, 56)
    info_font = get_font(FONT_REGULAR, 34)
    salary_font = get_font(FONT_BOLD, 36)

    draw.text((60, 55), "SPIDERHIRE", fill=(255, 190, 40), font=brand_font)
    draw.text((60, 100), "NEW JOB ALERT", fill=(150, 190, 255), font=info_font)

    y = 175
    for line in wrap_text(draw, job["title"], title_font, 1040):
        draw.text((60, y), line, fill=(255, 255, 255), font=title_font)
        y += 68

    y += 25
    draw.text((60, y), f"Company: {job['company']}"[:55], fill=(190, 215, 255), font=info_font)
    y += 55
    draw.text((60, y), f"Location: {job['location']}"[:55], fill=(190, 215, 255), font=info_font)
    y += 55
    draw.text((60, y), f"Salary: {job['salary']}", fill=(120, 255, 170), font=salary_font)

    draw.text((60, 555), "Apply now on SpiderHire", fill=(255, 190, 40), font=info_font)

    image_path = "job_card.png"
    img.save(image_path)
    return image_path

def send_job_to_telegram(job):
    if not BOT_TOKEN or not CHANNEL_ID:
        raise ValueError("Missing Telegram bot token or channel ID secrets.")

    image_path = create_job_image(job)

    title = html.escape(job["title"])
    company = html.escape(job["company"])
    location = html.escape(job["location"])
    salary = html.escape(job["salary"])
    url = html.escape(job["url"])
    hashtags = make_hashtags(job)

    caption = f"""🕷️ <b>SpiderHire Job Alert</b>

<b>{title}</b>

🏢 <b>Company:</b> {company}
📍 <b>Location:</b> {location}
💰 <b>Salary:</b> {salary}

🔗 <b>Apply:</b> {url}

{hashtags}"""

    telegram_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"

    with open(image_path, "rb") as photo:
        response = requests.post(
            telegram_url,
            data={
                "chat_id": CHANNEL_ID,
                "caption": caption[:1024],
                "parse_mode": "HTML"
            },
            files={"photo": photo},
            timeout=60
        )

    if response.status_code != 200:
        raise RuntimeError(f"Telegram error {response.status_code}: {response.text}")

    print(f"Posted: {job['title']} at {job['company']}")

def main():
    if not BOT_TOKEN or not CHANNEL_ID:
        print("Missing Telegram bot token or channel ID secrets.")
        return

    seen_jobs = load_seen_jobs()
    jobs = fetch_jobs()

    print(f"Fetched {len(jobs)} jobs")
    print(f"Already posted: {len(seen_jobs)}")

    posted_count = 0

    for job in jobs:
        if posted_count >= MAX_POSTS_PER_RUN:
            break

        job_id = job["id"]

        if job_id in seen_jobs:
            continue

        try:
            send_job_to_telegram(job)
            seen_jobs.add(job_id)
            posted_count += 1
        except Exception as e:
            print(f"Failed to post job {job_id}: {e}")

    save_seen_jobs(seen_jobs)
    print(f"New jobs posted: {posted_count}")

if __name__ == "__main__":
    main()
