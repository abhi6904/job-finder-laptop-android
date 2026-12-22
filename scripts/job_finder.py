
import json
import re
import html
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path("site/jobs.json")
MAX_JOBS = 10

# Roles based on actual professional experience
ROLE_KEYWORDS = [
    "manual tester",
    "manual qa engineer",
    "manual qa analyst",
    "manual test engineer",
    "qa analyst",
    "manual qa",
    "functional tester",
    "functional test engineer",
    "wms validation engineer",
    "wms tester",
    "wms test engineer",
    "validation engineer",
    "validation tester",
    "robotics test engineer",
    "robotics validation engineer",
    "agv test engineer",
    "amr test engineer",
    "amr deployment engineer",
    "application support engineer",
    "technical support engineer",
    "production support engineer",
    "software support engineer",
    "data validation analyst"
]

# Do not accept unrelated or automation-focused titles
EXCLUDE_TITLE = [
    "sdet",
    "automation engineer",
    "automation tester",
    "automation qa",
    "selenium engineer",
    "python developer",
    "software developer",
    "full stack",
    "bizdevops",
    "business development",
    "sales engineer",
    "network engineer",
    "embedded developer",
    "ict engineer",
    "devops engineer",
    "test architect"
]

# India-based locations only
INDIA_LOCATIONS = [
    "india",
    "gurugram",
    "gurgaon",
    "new delhi",
    "delhi",
    "noida",
    "faridabad",
    "ghaziabad",
    "greater noida",
    "bangalore",
    "bengaluru",
    "pune",
    "hyderabad",
    "chennai",
    "mumbai",
    "jaipur",
    "chandigarh",
    "haridwar",
    "dehradun",
    "ahmedabad",
    "kolkata",
    "lucknow",
    "kochi"
]

REMOTE_INDIA_TERMS = [
    "remote india",
    "india remote",
    "remote within india",
    "anywhere in india",
    "work from anywhere in india",
    "remote - india"
]

STARTUP_TERMS = [
    "startup",
    "start-up",
    "early stage",
    "seed funded",
    "series a",
    "series b"
]

SUPPORTING_SKILLS = [
    "postman",
    "api testing",
    "linux",
    "jira",
    "confluence",
    "wms",
    "inventory",
    "warehouse",
    "agv",
    "amr",
    "mqtt",
    "troubleshooting",
    "regression testing",
    "integration testing"
]

FEEDS = [
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    ("Remotive", "https://remotive.com/api/remote-jobs")
]


def fetch_json(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 JobFinder/4.0"}
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def is_india_job(location, description, remote):
    location_text = location.lower()
    description_text = description.lower()

    # Explicit Indian city or country
    if any(place in location_text for place in INDIA_LOCATIONS):
        return True, "India location"

    # Remote is accepted only when India eligibility is explicitly stated
    if any(term in location_text for term in REMOTE_INDIA_TERMS):
        return True, "Remote India"

    if any(term in description_text for term in REMOTE_INDIA_TERMS):
        return True, "Remote India - verify employer terms"

    # Do not assume unspecified remote means India eligible
    return False, "Not confirmed as India eligible"


def search_jobs():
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

            for job in jobs:
                title = clean(job.get("title"))
                company = clean(
                    job.get("company_name") or job.get("company")
                )
                location = clean(job.get("location"))
                description = clean(job.get("description"))

                title_lower = title.lower()
                description_lower = description.lower()

                # Reject unrelated job titles
                if any(word in title_lower for word in EXCLUDE_TITLE):
                    continue

                # Require a specific matching role in the title
                matched_roles = [
                    role for role in ROLE_KEYWORDS
                    if role in title_lower
                ]

                if not matched_roles:
                    continue

                # Check location eligibility
                remote = bool(job.get("remote", False))

                eligible, location_status = is_india_job(
                    location, description, remote
                )

                if not eligible:
                    continue

                # Supporting skills improve ranking
                matched_skills = [
                    skill for skill in SUPPORTING_SKILLS
                    if skill in description_lower
                ]

                company_text = (
                    company + " " + description
                ).lower()

                startup_hint = any(
                    term in company_text for term in STARTUP_TERMS
                )

                score = min(
                    100,
                    65
                    + min(len(matched_roles), 2) * 8
                    + min(len(matched_skills), 5) * 2
                    + (5 if startup_hint else 0)
                )

                job_url = job.get("url") or job.get("job_url", "")

                if not job_url:
                    continue

                results.append({
                    "title": title,
                    "company": company or "Not listed",
                    "location": location or "Not specified",
                    "location_status": location_status,
                    "url": job_url,
                    "source": source,
                    "match_score": score,
                    "startup_priority_hint": startup_hint,
                    "matched_roles": matched_roles,
                    "matched_skills": matched_skills,
                    "description": description[:1500],
                    "salary": job.get("salary", "Not listed"),
                    "posted_at": job.get("created_at")
                                 or job.get("publication_date", "")
                })

        except Exception as error:
            print(f"{source} error: {error}")

    # Remove duplicates
    unique = {
        job["url"]: job for job in results
    }

    # Rank startup keyword indications first, then role match
    shortlisted = sorted(
        unique.values(),
        key=lambda job: (
            job["startup_priority_hint"],
            job["match_score"]
        ),
        reverse=True
    )[:MAX_JOBS]

    print(f"India-eligible matching jobs: {len(unique)}")
    print(f"Final shortlist: {len(shortlisted)}")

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
