
import json
import re
import html
import os
import base64
import urllib.request
import urllib.parse
from html.parser import HTMLParser
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path("site/jobs.json")
MAX_JOBS = 10

ROLE_KEYWORDS = [
    "manual tester", "manual qa", "manual test engineer",
    "qa analyst", "qa engineer", "functional tester",
    "functional test engineer", "software tester",
    "software testing engineer", "testing engineer",
    "validation engineer", "validation tester",
    "wms validation", "wms tester", "wms test engineer",
    "robotics test", "robotics validation",
    "agv test", "amr test", "amr deployment",
    "application support", "technical support",
    "production support", "software support",
    "data validation"
]

EXCLUDE_TITLE = [
    "sdet", "automation engineer", "automation tester",
    "automation qa", "automation architect",
    "selenium engineer", "python developer",
    "software developer", "full stack",
    "bizdevops", "business development",
    "sales engineer", "network engineer",
    "embedded developer", "devops engineer",
    "test architect"
]

INDIA_LOCATIONS = [
    "india", "gurugram", "gurgaon", "new delhi", "delhi",
    "noida", "faridabad", "ghaziabad", "greater noida",
    "bangalore", "bengaluru", "pune", "hyderabad",
    "chennai", "mumbai", "jaipur", "chandigarh",
    "haridwar", "dehradun", "ahmedabad", "kolkata",
    "lucknow", "kochi"
]

REMOTE_INDIA_TERMS = [
    "remote india", "india remote", "remote within india",
    "anywhere in india", "work from anywhere in india",
    "remote - india", "remote, india"
]

SUPPORTING_SKILLS = [
    "postman", "api testing", "linux", "jira", "confluence",
    "wms", "inventory", "warehouse", "agv", "amr", "mqtt",
    "troubleshooting", "regression testing", "integration testing",
    "functional testing", "manual testing", "validation"
]

STARTUP_TERMS = [
    "startup", "start-up", "early stage",
    "seed funded", "series a", "series b"
]

FEEDS = [
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    ("Remotive", "https://remotive.com/api/remote-jobs")
]


def fetch_json(url, headers=None):
    request = urllib.request.Request(
        url,
        headers=headers or {"User-Agent": "Mozilla/5.0 JobFinder"}
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def is_india_job(location, description):
    text = (location + " " + description).lower()

    if any(place in location.lower() for place in INDIA_LOCATIONS):
        return True, "India location"

    if any(term in text for term in REMOTE_INDIA_TERMS):
        return True, "Remote India - stated in listing"

    return False, "India eligibility not confirmed"


def experience_ok(text):
    """Reject clearly unsuitable experience ranges; retain unknown ranges."""
    text = text.lower()

    patterns = [
        r"(\d+)\s*(?:-|to)\s*(\d+)\s*(?:years|yrs)",
        r"(\d+)\s*\+\s*(?:years|yrs)",
        r"(\d+)\s*(?:years|yrs)\s+of experience"
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if not match:
            continue

        if len(match.groups()) == 2:
            minimum, maximum = map(int, match.groups())
            if minimum > 6 or maximum < 3:
                return False
        else:
            minimum = int(match.group(1))
            if minimum > 6:
                return False

    return True


def make_job(title, company, location, description, url, source,
             salary="Not listed", posted_at=""):
    title = clean(title)
    company = clean(company) or "Not listed"
    location = clean(location) or "Not specified"
    description = clean(description)

    if not title or not url:
        return None

    title_lower = title.lower()
    combined = (title + " " + description).lower()

    if any(word in title_lower for word in EXCLUDE_TITLE):
        return None

    matched_roles = [
        role for role in ROLE_KEYWORDS
        if role in title_lower
    ]

    # Generic testing titles must also mention relevant manual/validation work.
    generic_testing = any(
        phrase in title_lower
        for phrase in ["testing engineer", "software tester", "test engineer"]
    )

    if not matched_roles and not (
        generic_testing and any(
            word in combined for word in [
                "manual", "functional", "validation", "regression", "wms"
            ]
        )
    ):
        return None

    # Reject descriptions that clearly make automation the main requirement.
    automation_heavy = (
        ("selenium" in combined or "playwright" in combined)
        and any(term in combined for term in [
            "mandatory automation", "strong automation",
            "automation framework", "automation testing experience"
        ])
    )
    if automation_heavy:
        return None

    eligible, location_status = is_india_job(location, description)
    if not eligible:
        return None

    if not experience_ok(title + " " + description):
        return None

    matched_skills = [
        skill for skill in SUPPORTING_SKILLS
        if skill in combined
    ]

    startup_hint = any(
        term in (company + " " + description).lower()
        for term in STARTUP_TERMS
    )

    score = min(
        100,
        60
        + min(len(matched_roles), 3) * 7
        + min(len(matched_skills), 5) * 2
        + (4 if startup_hint else 0)
    )

    return {
        "title": title,
        "company": company,
        "location": location,
        "location_status": location_status,
        "url": url,
        "source": source,
        "match_score": score,
        "startup_priority_hint": startup_hint,
        "matched_roles": matched_roles,
        "matched_skills": matched_skills,
        "description": description[:1500],
        "salary": salary or "Not listed",
        "posted_at": posted_at
    }


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            attrs = dict(attrs)
            href = attrs.get("href", "")
            if href:
                self.current = {"url": href, "text": ""}

    def handle_data(self, data):
        if self.current is not None:
            self.current["text"] += data + " "

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            self.current["text"] = clean(self.current["text"])
            self.links.append(self.current)
            self.current = None


def decode_gmail_body(payload):
    chunks = []

    def walk(part):
        mime = part.get("mimeType", "")
        body = part.get("body", {})
        data = body.get("data")

        if data and mime in ("text/html", "text/plain"):
            try:
                decoded = base64.urlsafe_b64decode(data + "===")
                chunks.append(decoded.decode("utf-8", errors="replace"))
            except Exception:
                pass

        for child in part.get("parts", []):
            walk(child)

    walk(payload)
    return "\n".join(chunks)


def gmail_access_token():
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    refresh_token = os.getenv("GOOGLE_REFRESH_TOKEN")

    if not all([client_id, client_secret, refresh_token]):
        print("Gmail alerts skipped: Gmail API secrets are not configured.")
        return None

    data = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token"
    }).encode()

    request = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode())["access_token"]


def search_gmail_alerts():
    token = gmail_access_token()
    if not token:
        return []

    headers = {"Authorization": "Bearer " + token}
    query = urllib.parse.quote(
        'newer_than:3d (from:naukrialerts@naukri.com '
        'OR from:donotreply@jobalert.indeed.com)'
    )

    url = (
        "https://gmail.googleapis.com/gmail/v1/users/me/messages"
        f"?q={query}&maxResults=50"
    )

    try:
        listing = fetch_json(url, headers)
    except Exception as error:
        print("Gmail message search error:", error)
        return []

    results = []

    for item in listing.get("messages", []):
        try:
            message = fetch_json(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/"
                + item["id"] + "?format=full",
                headers
            )

            payload = message.get("payload", {})
            body = decode_gmail_body(payload)
            if not body:
                continue

            parser = LinkParser()
            parser.feed(body)

            plain = clean(body)
            lower_body = body.lower()

            for link in parser.links:
                job_url = html.unescape(link["url"])
                parsed = urllib.parse.urlparse(job_url)
                host = parsed.netloc.lower()

                if "naukri.com" in host:
                    if "/jd/job-listings" not in parsed.path:
                        continue
                    source = "Naukri"
                elif host == "in.indeed.com":
                    if not (
                        "/rc/clk/dl" in parsed.path
                        or "/viewjob" in parsed.path
                    ):
                        continue
                    source = "Indeed"
                else:
                    continue

                title = link["text"]
                if not title or title.lower() in [
                    "apply", "apply now", "view job", "click here"
                ]:
                    continue

                # Use nearby email text as context for company, location and skills.
                position = body.find(link["url"])
                context = clean(body[max(0, position - 1200):position + 1800])

                # Avoid accepting a generic email heading as a job title.
                if len(title) > 140:
                    continue

                company = "Not listed"
                location = "Not specified"

                # Extract common city names if present in the job card text.
                city_names = [
                    "Gurugram", "Gurgaon", "Delhi", "Noida", "Faridabad",
                    "Pune", "Bengaluru", "Bangalore", "Hyderabad",
                    "Chennai", "Mumbai", "Jaipur", "Chandigarh"
                ]
                for city in city_names:
                    if city.lower() in context.lower():
                        location = city
                        break

                job = make_job(
                    title=title,
                    company=company,
                    location=location,
                    description=context,
                    url=job_url,
                    source=source
                )

                if job:
                    results.append(job)

        except Exception as error:
            print("Could not process one Gmail alert:", error)

    print("Naukri/Indeed alert matches:", len(results))
    return results


def search_public_feeds():
    results = []

    for source, url in FEEDS:
        try:
            data = fetch_json(url)
            jobs = (
                data.get("data", [])
                if source == "Arbeitnow"
                else data.get("jobs", [])
            )

            print(f"{source}: received {len(jobs)} jobs")

            for item in jobs:
                job = make_job(
                    title=item.get("title", ""),
                    company=item.get("company_name") or item.get("company", ""),
                    location=item.get("location", ""),
                    description=item.get("description", ""),
                    url=item.get("url") or item.get("job_url", ""),
                    source=source,
                    salary=item.get("salary", "Not listed"),
                    posted_at=item.get("created_at")
                               or item.get("publication_date", "")
                )
                if job:
                    results.append(job)

        except Exception as error:
            print(f"{source} error:", error)

    return results


def search_jobs():
    results = search_public_feeds()
    results.extend(search_gmail_alerts())

    unique = {}
    for job in results:
        unique[job["url"]] = job

    shortlisted = sorted(
        unique.values(),
        key=lambda job: (
            job["source"] in ("Naukri", "Indeed"),
            job["startup_priority_hint"],
            job["match_score"]
        ),
        reverse=True
    )[:MAX_JOBS]

    print("Total unique matches:", len(unique))
    print("Final shortlist:", len(shortlisted))
    return shortlisted


def main():
    jobs = search_jobs()

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_jobs": len(jobs),
        "jobs": jobs
    }

    OUTPUT.write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print(f"Saved {len(jobs)} jobs")


if __name__ == "__main__":
    main()
