
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path("site/jobs.json")
MAX_JOBS = 10

INCLUDE = [
    "manual tester", "manual qa", "qa analyst", "functional tester",
    "validation engineer", "wms", "warehouse management",
    "robotics", "agv", "amr", "application support",
    "technical support", "data validation"
]

EXCLUDE = [
    "senior sdet", "lead sdet", "automation architect",
    "automation only", "5+ years selenium", "expert selenium"
]

LOCATION_TERMS = [
    "india", "gurugram", "gurgaon", "delhi", "noida",
    "remote", "work from home", "india remote"
]

FEEDS = [
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    ("Remotive", "https://remotive.com/api/remote-jobs")
]


def fetch_json(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "JobFinder/1.0"}
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def get_jobs():
    results = []

    for source, url in FEEDS:
        try:
            data = fetch_json(url)
            jobs = data.get("data", []) if source == "Arbeitnow" else data.get("jobs", [])

            for job in jobs:
                title = job.get("title", "")
                description = re.sub(
                    r"<[^>]+>", " ",
                    job.get("description", "") or ""
                )
                location = job.get("location", "") or ""
                tags = job.get("tags", [])
                text = " ".join([
                    title, description, location,
                    " ".join(tags) if isinstance(tags, list) else str(tags)
                ]).lower()

                if any(word in text for word in EXCLUDE):
                    continue

                matches = [
                    word for word in INCLUDE if word in text
                ]
                if not matches:
                    continue

                location_text = location.lower()
                remote = bool(job.get("remote", False))
                if not remote and not any(
                    word in location_text for word in LOCATION_TERMS
                ):
                    continue

                score = min(100, 45 + len(matches) * 10)
                results.append({
                    "title": title,
                    "company": job.get("company_name")
                                or job.get("company", "Not listed"),
                    "location": location or "Not specified",
                    "url": job.get("url") or job.get("job_url", ""),
                    "source": source,
                    "match_score": score,
                    "matched_skills": matches,
                    "description": description[:1200],
                    "salary": job.get("salary", "Not listed"),
                    "posted_at": job.get("created_at")
                                 or job.get("publication_date", "")
                })

        except Exception as error:
            print(f"Could not fetch {source}: {error}")

    # Remove duplicate listings by URL
    unique = {}
    for job in results:
        if job["url"]:
            unique[job["url"]] = job

    return sorted(
        unique.values(),
        key=lambda item: item["match_score"],
        reverse=True
    )[:MAX_JOBS]


def main():
    jobs = get_jobs()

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

    print(f"Saved {len(jobs)} matching jobs to {OUTPUT}")


if __name__ == "__main__":
    main()
