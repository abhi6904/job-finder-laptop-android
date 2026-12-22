
const GITHUB_FILE = "site/naukri-jobs.json";

document.addEventListener("DOMContentLoaded", async () => {
  const status = document.getElementById("status");

  const searchFields = [
    "keywords",
    "location",
    "experience",
    "salary",
    "jobType"
  ];

  const profileFields = [
    "fullName",
    "email",
    "phone",
    "profileLocation",
    "profileExperience",
    "company",
    "designation",
    "skills",
    "notice"
  ];

  const githubFields = [
    "githubUser",
    "githubRepo",
    "githubToken"
  ];

  function getValues(fields) {
    const result = {};
    fields.forEach(id => {
      result[id] = document.getElementById(id).value.trim();
    });
    return result;
  }

  function setValues(fields, data) {
    if (!data) return;
    fields.forEach(id => {
      if (data[id] !== undefined) {
        document.getElementById(id).value = data[id];
      }
    });
  }

  // Load saved settings
  const saved = await chrome.storage.local.get([
    "naukriPreferences",
    "naukriProfile",
    "githubSettings"
  ]);

  setValues(searchFields, saved.naukriPreferences);
  setValues(profileFields, saved.naukriProfile);
  setValues(githubFields, saved.githubSettings);

  // Save job search preferences
  document.getElementById("save").addEventListener("click", async () => {
    await chrome.storage.local.set({
      naukriPreferences: getValues(searchFields)
    });

    status.textContent = "Search preferences saved.";
  });

  // Open Naukri job search
  document.getElementById("search").addEventListener("click", async () => {
    const preferences = getValues(searchFields);

    if (!preferences.keywords || !preferences.location) {
      status.textContent = "Enter keywords and location first.";
      return;
    }

    await chrome.storage.local.set({
      naukriPreferences: preferences
    });

    const slug = value => value.toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");

    const keyword = preferences.keywords.split(",")[0].trim();
    const location = preferences.location.split(",")[0].trim();

    const url =
      `https://www.naukri.com/${slug(keyword)}-jobs-in-${slug(location)}`;

    await chrome.tabs.create({ url });

    status.textContent = "Naukri search opened.";
  });

  // Save application profile
  document.getElementById("saveProfile").addEventListener("click", async () => {
    await chrome.storage.local.set({
      naukriProfile: getValues(profileFields)
    });

    status.textContent = "Application profile saved.";
  });

  // Ask the Naukri page to fill supported fields
  document.getElementById("fillApplication").addEventListener("click", async () => {
    const tabs = await chrome.tabs.query({
      active: true,
      currentWindow: true
    });

    const tab = tabs[0];

    if (!tab || !tab.url || !tab.url.includes("naukri.com")) {
      status.textContent = "Open a Naukri application page first.";
      return;
    }

    const profile = getValues(profileFields);

    await chrome.storage.local.set({
      naukriProfile: profile
    });

    try {
      const response = await chrome.tabs.sendMessage(tab.id, {
        type: "NAUKRI_ASSISTANT_AUTOFILL",
        profile
      });

      status.textContent = response?.message ||
        "Autofill request sent. Please check the form.";
    } catch (error) {
      status.textContent =
        "Refresh the Naukri page and try again.";
    }
  });

  // Save GitHub settings
  document.getElementById("saveGithub").addEventListener("click", async () => {
    const settings = getValues(githubFields);

    if (!settings.githubUser || !settings.githubRepo ||
        !settings.githubToken) {
      status.textContent = "Enter username, repository and token.";
      return;
    }

    await chrome.storage.local.set({
      githubSettings: settings
    });

    status.textContent = "GitHub settings saved in this Chrome profile.";
  });

  // Convert data to Base64 for GitHub API
  function toBase64(value) {
    const bytes = new TextEncoder().encode(value);
    let binary = "";

    bytes.forEach(byte => {
      binary += String.fromCharCode(byte);
    });

    return btoa(binary);
  }

  // Upload Naukri job records to a separate repository file
  document.getElementById("syncGithub").addEventListener("click", async () => {
    status.textContent = "Preparing GitHub sync...";

    try {
      const stored = await chrome.storage.local.get([
        "naukriJobs",
        "githubSettings"
      ]);

      const jobs = stored.naukriJobs || [];
      const settings = stored.githubSettings;

      if (!settings?.githubToken ||
          !settings?.githubUser ||
          !settings?.githubRepo) {
        status.textContent = "Save GitHub settings first.";
        return;
      }

      if (jobs.length === 0) {
        status.textContent =
          "No Naukri jobs collected yet. Open Naukri search results first.";
        return;
      }

      const { githubUser, githubRepo, githubToken } = settings;

      const apiUrl =
        `https://api.github.com/repos/${encodeURIComponent(githubUser)}/${encodeURIComponent(githubRepo)}/contents/${GITHUB_FILE}`;

      const headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${githubToken}`,
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json"
      };

      // Preserve any existing Naukri records
      let existing = [];
      let sha = null;

      const getResponse = await fetch(apiUrl, { headers });

      if (getResponse.ok) {
        const file = await getResponse.json();
        sha = file.sha;

        const decoded = atob(file.content.replace(/\s/g, ""));
        const bytes = Uint8Array.from(decoded, c => c.charCodeAt(0));
        const content = new TextDecoder().decode(bytes);

        const parsed = JSON.parse(content);
        existing = Array.isArray(parsed.jobs) ? parsed.jobs : [];
      } else if (getResponse.status !== 404) {
        throw new Error(
          `GitHub read failed: ${getResponse.status}. Check token permissions.`
        );
      }

      // Merge jobs using their listing URL
      const merged = new Map();

      existing.forEach(job => {
        if (job.url) merged.set(job.url, job);
      });

      jobs.forEach(job => {
        if (!job.url) return;

        const previous = merged.get(job.url) || {};

        merged.set(job.url, {
          ...previous,
          ...job,
          source: "Naukri",
          status: previous.status || "Found",
          collected_at: new Date().toISOString()
        });
      });

      const output = {
        updated_at: new Date().toISOString(),
        total_jobs: merged.size,
        jobs: Array.from(merged.values())
      };

      const body = {
        message: "Sync Naukri jobs from Chrome extension",
        content: toBase64(JSON.stringify(output, null, 2))
      };

      if (sha) body.sha = sha;

      const putResponse = await fetch(apiUrl, {
        method: "PUT",
        headers,
        body: JSON.stringify(body)
      });

      if (!putResponse.ok) {
        const error = await putResponse.json().catch(() => ({}));
        throw new Error(
          error.message || `GitHub upload failed: ${putResponse.status}`
        );
      }

      status.textContent =
        `${jobs.length} collected Naukri jobs synced to GitHub.`;
    } catch (error) {
      status.textContent = "Sync error: " + error.message;
    }
  });
});
