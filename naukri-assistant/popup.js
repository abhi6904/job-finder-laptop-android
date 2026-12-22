const $ = (id) => document.getElementById(id);

function setStatus(message) {
  $("status").textContent = message;
}

async function getStoredData() {
  return await chrome.storage.local.get([
    "naukriPreferences",
    "naukriProfile",
    "githubSettings"
  ]);
}

document.addEventListener("DOMContentLoaded", async () => {
  const data = await getStoredData();

  if (data.naukriPreferences) {
    const p = data.naukriPreferences;
    $("keywords").value = p.keywords || "";
    $("location").value = p.location || "";
    $("experience").value = p.experience ?? 5;
    $("salary").value = p.salary ?? 4;
    $("jobType").value = p.jobType || "all";
  }

  if (data.naukriProfile) {
    for (const [key, value] of Object.entries(data.naukriProfile)) {
      if ($(key)) $(key).value = value || "";
    }
  }

  if (data.githubSettings) {
    $("githubUser").value = data.githubSettings.username || "abhi6904";
    $("githubRepo").value = data.githubSettings.repo || "job-finder-laptop-android";
    $("githubToken").value = data.githubSettings.token || "";
  }
});

$("save").addEventListener("click", async () => {
  const preferences = {
    keywords: $("keywords").value.trim(),
    location: $("location").value.trim(),
    experience: $("experience").value,
    salary: $("salary").value,
    jobType: $("jobType").value
  };

  await chrome.storage.local.set({
    naukriPreferences: preferences
  });

  setStatus("Search preferences saved.");
});

$("search").addEventListener("click", async () => {
  const keywords = $("keywords").value.split(",")[0].trim();
  const location = $("location").value.split(",")[0].trim();

  if (!keywords) {
    setStatus("Please enter a job keyword.");
    return;
  }

  const keywordSlug = keywords.toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

  const locationSlug = location.toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

  const url = new URL(
    `https://www.naukri.com/${keywordSlug}-jobs-in-${locationSlug}`
  );

  url.searchParams.set("experience", $("experience").value);
  url.searchParams.set("salary", $("salary").value);

  await chrome.tabs.create({ url: url.toString() });

  setStatus("Naukri search page opened. Job listings will be collected from the page.");
});

$("saveProfile").addEventListener("click", async () => {
  const profile = {
    fullName: $("fullName").value.trim(),
    email: $("email").value.trim(),
    phone: $("phone").value.trim(),
    profileLocation: $("profileLocation").value.trim(),
    profileExperience: $("profileExperience").value.trim(),
    company: $("company").value.trim(),
    designation: $("designation").value.trim(),
    skills: $("skills").value.trim(),
    notice: $("notice").value.trim()
  };

  await chrome.storage.local.set({
    naukriProfile: profile
  });

  setStatus("Application profile saved.");
});

$("fillForm").addEventListener("click", async () => {
  const data = await chrome.storage.local.get("naukriProfile");

  if (!data.naukriProfile) {
    setStatus("Please save your application profile first.");
    return;
  }

  const tabs = await chrome.tabs.query({
    active: true,
    currentWindow: true
  });

  const tab = tabs[0];

  if (!tab || !tab.url || !tab.url.includes("naukri.com")) {
    setStatus("First open a Naukri application form in the active tab.");
    return;
  }

  try {
    const response = await chrome.tabs.sendMessage(tab.id, {
      action: "AUTOFILL",
      profile: data.naukriProfile
    });

    setStatus(response?.message || "Fill request sent. Please check the form.");
  } catch (error) {
    setStatus("Could not access this page. Refresh the Naukri tab and try again.");
  }
});

$("saveGithub").addEventListener("click", async () => {
  const settings = {
    username: $("githubUser").value.trim(),
    repo: $("githubRepo").value.trim(),
    token: $("githubToken").value.trim()
  };

  if (!settings.username || !settings.repo || !settings.token) {
    setStatus("Enter GitHub username, repository and token.");
    return;
  }

  await chrome.storage.local.set({
    githubSettings: settings
  });

  setStatus("GitHub settings saved on this device.");
});

function encodeBase64(text) {
  return btoa(unescape(encodeURIComponent(text)));
}

function decodeBase64(text) {
  return decodeURIComponent(escape(atob(text)));
}

async function githubRequest(url, token, options = {}) {
  return fetch(url, {
    ...options,
    headers: {
      "Accept": "application/vnd.github+json",
      "Authorization": `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
      ...(options.headers || {})
    }
  });
}

$("sync").addEventListener("click", async () => {
  try {
    setStatus("Checking collected Naukri jobs...");

    const data = await chrome.storage.local.get([
      "githubSettings",
      "naukriJobs"
    ]);

    const settings = data.githubSettings;

    if (!settings?.username || !settings?.repo || !settings?.token) {
      setStatus("Save your GitHub settings first.");
      return;
    }

    const tabs = await chrome.tabs.query({
      active: true,
      currentWindow: true
    });

    if (tabs[0]?.url?.includes("naukri.com")) {
      try {
        await chrome.tabs.sendMessage(tabs[0].id, {
          action: "COLLECT_JOBS"
        });
      } catch (_) {
        // Previously collected jobs can still be synced.
      }
    }

    const latest = await chrome.storage.local.get("naukriJobs");
    const newJobs = Array.isArray(latest.naukriJobs)
      ? latest.naukriJobs
      : [];

    if (newJobs.length === 0) {
      setStatus("No Naukri jobs collected yet. Open a Naukri job search results page first.");
      return;
    }

    const path = "site/naukri-jobs.json";
    const apiUrl =
      `https://api.github.com/repos/${encodeURIComponent(settings.username)}/${encodeURIComponent(settings.repo)}/contents/${path}`;

    setStatus("Reading existing dashboard jobs from GitHub...");

    const getResponse = await githubRequest(apiUrl, settings.token);

    let existingJobs = [];
    let sha = null;

    if (getResponse.ok) {
      const file = await getResponse.json();
      sha = file.sha;

      if (file.content) {
        const decoded = decodeBase64(file.content.replace(/\n/g, ""));
        const parsed = JSON.parse(decoded);
        existingJobs = Array.isArray(parsed.jobs) ? parsed.jobs : [];
      }
    } else if (getResponse.status !== 404) {
      const errorText = await getResponse.text();
      throw new Error(`GitHub read failed (${getResponse.status}): ${errorText}`);
    }

    const merged = new Map();

    for (const job of existingJobs) {
      if (job.url) merged.set(job.url, job);
    }

    for (const job of newJobs) {
      if (!job.url) continue;

      const previous = merged.get(job.url);

      merged.set(job.url, {
        ...job,
        status: previous?.status || job.status || "Found"
      });
    }

    const output = {
      updated_at: new Date().toISOString(),
      total_jobs: merged.size,
      jobs: Array.from(merged.values())
    };

    const body = {
      message: "Sync Naukri jobs from Naukri Job Assistant",
      content: encodeBase64(JSON.stringify(output, null, 2))
    };

    if (sha) body.sha = sha;

    setStatus("Uploading Naukri jobs to GitHub...");

    const putResponse = await githubRequest(apiUrl, settings.token, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(body)
    });

    if (!putResponse.ok) {
      const errorText = await putResponse.text();
      throw new Error(`GitHub upload failed (${putResponse.status}): ${errorText}`);
    }

    setStatus(`${newJobs.length} collected jobs synced to GitHub. Total stored: ${output.total_jobs}.`);
  } catch (error) {
    setStatus(error.message || "Sync failed. Please check your GitHub settings.");
  }
});
