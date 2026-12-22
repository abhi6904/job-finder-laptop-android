
import json
import re
import html
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

OUTPUT = Path("site/jobs.json")
MAX_JOBS = 10

ROLE_KEYWORDS = [
    "manual tester",
    "manual qa",
    "manual test engineer",
    "qa analyst",
    "qa engineer",
    "functional tester",
    "functional test engineer",
    "software tester",
    "software testing engineer",
    "testing engineer",
    "validation engineer",
    "validation tester",
    "wms validation",
    "wms tester",
    "wms test engineer",
    "robotics test",
    "robotics validation",
    "agv test",
    "amr test",
    "amr deployment",
    "application support",
    "technical support",
    "production support",
    "software support",
    "data validation"
]

EXCLUDE_TITLE = [
    "sdet",
    "automation engineer",
    "automation tester",
    "automation qa",
    "automation architect",
    "selenium engineer",
    "python developer",
    "software developer",
    "full stack",
    "bizdevops",
    "business development",
    "sales engineer",
    "network engineer",
    "embedded developer",
    "devops engineer",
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
    "remote india",
    "india remote",
    "remote within india",
    "anywhere in india",
    "work from anywhere in india",
    "remote - india",
    "remote, india"
]

SUPPORTING_SKILLS = [
    "postman", "api testing", "linux", "jira", "confluence",
    "wms", "inventory", "warehouse", "agv", "amr", "mqtt",
    "troubleshooting", "regression testing", "integration testing",
    "functional testing", "manual testing", "validation"
]

FEEDS = [
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    ("Remotive", "https://remotive.com/api/remote-jobs")
]


def fetch_json(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 JobFinder"}
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def is_india_job(location, description):
    location_lower = location.lower()
    combined = (location + " " + description).lower()

    if any(place in location_lower for place in INDIA_LOCATIONS):
        return True, "India location"

    if any(term in combined for term in REMOTE_INDIA_TERMS):
        return True, "Remote India - stated in listing"

    return False, "India eligibility not confirmed"


def experience_ok(text):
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


def application_details(url):
    host = urlparse(url).netloc.lower()
    host = host.split(":")[0]

    if host == "naukri.com" or host.endswith(".naukri.com"):
        return "Naukri listing", "manual", False

    if host == "indeed.com" or host.endswith(".indeed.com"):
        return "Indeed listing", "manual", False

    return "External or unverified link", "manual", False


def make_job(title, company, location, description, url, source,
             salary="Not listed", posted_at=""):

    title = clean(title)
    company = clean(company) or "Not listed"
    location = clean(location) or "Not specified"
    description = clean(description)

    if not title or not url:
        return None

    if not url.startswith("https://"):
        return None

    title_lower = title.lower()
    combined = (title + " " + description).lower()

    if any(word in title_lower for word in EXCLUDE_TITLE):
        return None

    matched_roles = [
        role for role in ROLE_KEYWORDS
        if role in title_lower
    ]

    generic_testing = any(
        phrase in title_lower
        for phrase in [
            "testing engineer",
            "software tester",
            "test engineer"
        ]
    )

    if not matched_roles and not (
        generic_testing and any(
            word in combined
            for word in [
                "manual",
                "functional",
                "validation",
                "regression",
                "wms"
            ]
        )
    ):
        return None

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
        return None

    eligible, location_status = is_india_job(
        location, description
    )

    if not eligible:
        return None

    if not experience_ok(title + " " + description):
        return None

    matched_skills = [
        skill for skill in SUPPORTING_SKILLS
        if skill in combined
    ]

    score = min(
        100,
        60
        + min(len(matched_roles), 3) * 7
        + min(len(matched_skills), 5) * 2
    )

    application_type, application_method, auto_apply = (
        application_details(url)
    )

    return {
        "title": title,
        "company": company,
        "location": location,
        "location_status": location_status,
        "url": url,
        "source": source,
        "match_score": score,
        "matched_roles": matched_roles,
        "matched_skills": matched_skills,
        "description": description[:1500],
        "salary": salary or "Not listed",
        "posted_at": posted_at,

        # Application tracking
        "application_type": application_type,
        "application_method": application_method,
        "auto_apply_supported": auto_apply,
        "application_status": "pending_approval",
        "decision": "pending",
        "applied_by_user": False
    }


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
                    company=(
                        item.get("company_name")
                        or item.get("company", "")
                    ),
                    location=item.get("location", ""),
                    description=item.get("description", ""),
                    url=item.get("url") or item.get("job_url", ""),
                    source=source,
                    salary=item.get("salary", "Not listed"),
                    posted_at=(
                        item.get("created_at")
                        or item.get("publication_date", "")
                    )
                )

                if job:
                    results.append(job)

        except Exception as error:
            print(f"{source} error: {error}")

    return results


def search_jobs():
    results = search_public_feeds()

    unique = {}

    for job in results:
        unique[job["url"]] = job

    shortlisted = sorted(
        unique.values(),
        key=lambda job: job["match_score"],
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
