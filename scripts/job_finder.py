
import os
import re
import json
import imaplib
import email
import html
import hashlib
from email.header import decode_header
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

OUTPUT = Path("site/jobs.json")
MAX_JOBS = 10
DAYS_BACK = 14

ROLES = [
    "manual tester", "manual qa", "manual test engineer",
    "qa analyst", "qa engineer", "functional tester",
    "functional test engineer", "software tester",
    "testing engineer", "validation engineer",
    "validation tester", "wms validation", "wms tester",
    "robotics test", "robotics validation", "agv test",
    "amr test", "amr deployment", "application support",
    "technical support", "production support",
    "software support", "data validation"
]

EXCLUDE = [
    "sdet", "automation engineer", "automation tester",
    "automation qa", "selenium engineer", "python developer",
    "full stack", "bizdevops", "business development",
    "sales engineer", "network engineer", "embedded developer",
    "devops engineer", "test architect"
]

INDIA_LOCATIONS = [
    "india", "gurugram", "gurgaon", "delhi", "noida",
    "faridabad", "ghaziabad", "greater noida", "bangalore",
    "bengaluru", "pune", "hyderabad", "chennai", "mumbai",
    "jaipur", "chandigarh", "haridwar", "dehradun",
    "ahmedabad", "kolkata", "lucknow", "kochi"
]

REMOTE_INDIA = [
    "remote india", "india remote", "remote within india",
    "anywhere in india", "work from anywhere in india"
]


def decode_text(value):
    if not value:
        return ""
    parts = decode_header(value)
    result = ""
    for part, encoding in parts:
        if isinstance(part, bytes):
            result += part.decode(encoding or "utf-8", errors="replace")
        else:
            result += part
    return result


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


class JobLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current_url = None
        self.current_text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            attrs = dict(attrs)
            self.current_url = attrs.get("href")
            self.current_text = []

    def handle_data(self, data):
        if self.current_url:
            self.current_text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current_url:
            title = clean(" ".join(self.current_text))
            self.links.append((self.current_url, title))
            self.current_url = None
            self.current_text = []


def get_email_body(message):
    bodies = []

    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() in ("text/html", "text/plain"):
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    bodies.append(payload.decode(charset, errors="replace"))
    else:
        payload = message.get_payload(decode=True)
        if payload:
            charset = message.get_content_charset() or "utf-8"
            bodies.append(payload.decode(charset, errors="replace"))

    return "\n".join(bodies)


def is_supported_job_link(url, source):
    try:
        parsed = urlparse(url)
        host = parsed.netloc.lower().split(":")[0]
        path = parsed.path.lower()

        if source == "Naukri":
            return (
                (host == "naukri.com" or host.endswith(".naukri.com"))
                and ("/job-listings" in path or "/jd/" in path)
            )

        if source == "Indeed":
            return (
                (host == "indeed.com" or host.endswith(".indeed.com"))
                and (
                    "/rc/clk/dl" in path
                    or "/viewjob" in path
                    or "/pagead/clk" in path
                )
            )
    except Exception:
        return False

    return False


def identify_source(sender, subject):
    value = (sender + " " + subject).lower()

    if "naukri" in value:
        return "Naukri"

    if "indeed" in value:
        return "Indeed"

    return None


def india_match(text):
    value = text.lower()

    if any(term in value for term in REMOTE_INDIA):
        return True, "Remote India mentioned in alert"

    matches = [place for place in INDIA_LOCATIONS if place in value]

    if matches:
        return True, "India location mentioned in alert"

    return False, "India eligibility not confirmed"


def role_match(title, context):
    title_lower = title.lower()
    combined = (title + " " + context).lower()

    if any(term in title_lower for term in EXCLUDE):
        return False, []

    matched = [role for role in ROLES if role in title_lower]

    if not matched:
        return False, []

    automation_heavy = (
        ("selenium" in combined or "playwright" in combined)
        and any(term in combined for term in [
            "mandatory automation",
            "strong automation",
            "automation framework",
            "automation testing experience"
        ])
    )

    if automation_heavy:
        return False, []

    return True, matched


def extract_jobs_from_email(source, subject, body, received):
    parser = JobLinkParser()

    # Parse HTML links only. Plain-text links are handled separately.
    parser.feed(body)

    text_context = clean(body)
    results = []

    for url, anchor_title in parser.links:
        if not is_supported_job_link(url, source):
            continue

        title = anchor_title

        if not title or len(title) < 5:
            title = clean(subject)

        if len(title) > 160:
            continue

        matched, matched_roles = role_match(title, text_context)

        if not matched:
            continue

        eligible, location_status = india_match(
            title + " " + text_context
        )

        if not eligible:
            continue

        # Keep the original platform link. Do not follow tracking redirects.
        results.append({
            "title": title,
            "company": "Check job listing",
            "location": "Check job listing",
            "location_status": location_status,
            "url": url,
            "source": source,
            "match_score": min(95, 65 + len(matched_roles) * 5),
            "matched_roles": matched_roles,
            "matched_skills": [],
            "description": (
                "Extracted from your " + source +
                " job-alert email. Open the original listing "
                "to verify company, location and requirements."
            ),
            "salary": "Check job listing",
            "posted_at": received,
            "application_type": source + " listing - not verified",
            "application_method": "manual",
            "auto_apply_supported": False,
            "application_status": "pending_approval",
            "decision": "pending",
            "applied_by_user": False
        })

    return results


def fetch_job_alerts():
    address = os.environ.get("GMAIL_ADDRESS")
    password = os.environ.get("GMAIL_APP_PASSWORD")

    if not address or not password:
        print("Gmail credentials are missing.")
        print("Add GMAIL_ADDRESS and GMAIL_APP_PASSWORD in GitHub Secrets.")
        return []

    results = []
    mail = None

    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(address, password)
        mail.select("INBOX", readonly=True)

        since = (
            datetime.now(timezone.utc) -
            timedelta(days=DAYS_BACK)
        ).strftime("%d-%b-%Y")

        status, data = mail.search(
            None,
            "SINCE",
            since
        )

        if status != "OK":
            print("Could not search Gmail inbox.")
            return []

        message_ids = data[0].split()
        print("Recent emails found:", len(message_ids))

        for message_id in message_ids[-300:]:
            status, fetched = mail.fetch(message_id, "(RFC822)")

            if status != "OK":
                continue

            raw = fetched[0][1]
            message = email.message_from_bytes(raw)

            sender = decode_text(message.get("From", ""))
            subject = decode_text(message.get("Subject", ""))

            source = identify_source(sender, subject)

            if not source:
                continue

            body = get_email_body(message)

            try:
                received = parsedate_to_datetime(
                    message.get("Date", "")
                ).isoformat()
            except Exception:
                received = ""

            jobs = extract_jobs_from_email(
                source, subject, body, received
            )

            print(source, "alert:", subject, "| matches:", len(jobs))
            results.extend(jobs)

    except Exception as error:
        print("Gmail reading error:", str(error))
    finally:
        if mail:
            try:
                mail.logout()
            except Exception:
                pass

    return results


def main():
    jobs = fetch_job_alerts()

    unique = {}

    for job in jobs:
        unique[job["url"]] = job

    shortlist = sorted(
        unique.values(),
        key=lambda item: item["match_score"],
        reverse=True
    )[:MAX_JOBS]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_jobs": len(shortlist),
        "jobs": shortlist
    }

    OUTPUT.write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("Naukri/Indeed matches:", len(shortlist))
    print("Saved:", OUTPUT)


if __name__ == "__main__":
    main()
