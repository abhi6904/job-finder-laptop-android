
import json
import re
import html
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path("site/jobs.json")
MAX_JOBS = 10

# Roles matching your actual professional experience
ROLE_KEYWORDS = [
    "manual tester",
    "manual qa",
    "manual test engineer",
    "qa analyst",
    "qa engineer",
    "functional tester",
    "functional testing",
    "software tester",
    "test engineer",
    "validation engineer",
    "wms",
    "warehouse management",
    "robotics testing",
    "robotics validation",
    "agv",
    "amr",
    "deployment engineer",
    "application support",
    "technical support",
    "production support",
    "data validation"
]

# Supporting skills, not professional automation experience
SUPPORTING_KEYWORDS = [
    "postman",
    "api testing",
    "linux",
    "jira",
    "confluence",
    "inventory",
    "warehouse",
    "mqtt",
    "troubleshooting",
    "regression testing",
    "integration testing"
]

# Exclude automation-focused positions
EXCLUDE_KEYWORDS = [
    "sdet",
    "automation test engineer",
    "automation qa engineer",
    "automation architect",
    "selenium automation engineer",
    "python automation engineer",
    "test automation engineer",
    "qa automation engineer"
]

INDIA_LOCATIONS = [
    "india", "gurugram", "gurgaon", "delhi",
    "noida", "faridabad", "bangalore", "bengaluru",
    "pune", "hyderabad", "chennai", "mumbai"
]

FEEDS = [
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    ("Remotive", "https://remotive.com/api/remote-jobs")
]


def fetch_json(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 JobFinder/3.0"}
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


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

            print(f"{source}: {len(jobs)} listings received")

            for job in jobs:
                title = clean_text(job.get("title"))
                company = clean_text(
                    job.get("company_name") or job.get("company")
                )
                location = clean_text(job.get("location"))
                description = clean_text(job.get("description"))

                searchable = (
                    title + " " + description + " " + location
                ).lower()

                title_lower = title.lower()

                # Reject automation-focused job titles
                if any(word in title_lower for word in EXCLUDE_KEYWORDS):
                    continue

                # A relevant role title is mandatory
                matched_roles = [
                    word for word in ROLE_KEYWORDS
                    if word in title_lower
                ]

                if not matched_roles:
                    continue

                # Location screening
                india_match = any(
                    place in location.lower()
                    for place in INDIA_LOCATIONS
                )

                remote = bool(job.get("remote", False))

                if not india_match and not remote:
                    continue

                matched_skills = [
                    word for word in SUPPORTING_KEYWORDS
                    if word in searchable
                ]

                # Startup/growing-company priority:
                # keyword-based indication only, not verified company size.
                startup_terms = [
                    "startup", "start-up", "early stage",
                    "seed funded", "series a", "series b",
                    "venture backed"
                ]

                company_text = (company + " " + description).lower()

                startup_hint = any(
                    term in company_text for term in startup_terms
                )

                score = min(
                    100,
                    55 + len(matched_roles) * 7
                    + len(matched_skills) * 2
                    + (10 if india_match else 0)
                    + (5 if startup_hint else 0)
                )

                job_url = job.get("url") or job.get("job_url", "")
                if not job_url:
                    continue

                results.append({
                    "title": title,
                    "company": company or "Not listed",
                    "location": location or "Not specified",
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

    unique = {}
    for job in results:
        unique[job["url"]] = job

    # Startup keyword indications receive a ranking boost.
    sorted_jobs = sorted(
        unique.values(),
        key=lambda item: (
            item["startup_priority_hint"],
            item["match_score"]
        ),
        reverse=True
    )

    return sorted_jobs[:MAX_JOBS]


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

    print(f"Final shortlist: {len(jobs)} jobs")


if __name__ == "__main__":
    main()
