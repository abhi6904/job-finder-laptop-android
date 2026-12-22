
import json
from pathlib import Path
from datetime import datetime, timezone

PUBLIC_FILE = Path("site/jobs.json")
NAUKRI_FILE = Path("site/naukri-jobs.json")
MAX_JOBS = 100


def read_json(path):
    if not path.exists():
        return {"jobs": []}

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"jobs": []}


def main():
    public_data = read_json(PUBLIC_FILE)
    naukri_data = read_json(NAUKRI_FILE)

    # Keep the jobs already collected by your Chrome extension.
    existing_jobs = naukri_data.get("jobs", [])

    # Take only Naukri jobs found through Gmail alerts.
    alert_jobs = [
        job for job in public_data.get("jobs", [])
        if job.get("source") == "Naukri"
        and job.get("url", "").startswith("https://")
    ]

    # Merge without duplicating job URLs.
    merged = {}

    for job in existing_jobs + alert_jobs:
        url = job.get("url")
        if url:
            merged[url] = job

    jobs = list(merged.values())[-MAX_JOBS:]

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_jobs": len(jobs),
        "jobs": jobs
    }

    NAUKRI_FILE.parent.mkdir(parents=True, exist_ok=True)
    NAUKRI_FILE.write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("Existing Naukri jobs:", len(existing_jobs))
    print("New Gmail alert jobs:", len(alert_jobs))
    print("Total Naukri jobs saved:", len(jobs))


if __name__ == "__main__":
    main()
