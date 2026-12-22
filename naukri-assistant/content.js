function cleanText(value) {
  return (value || "").replace(/\s+/g, " ").trim();
}

function collectNaukriJobs() {
  const selectors = [
    'a[href*="job-listings-"]',
    'a[href*="/job-listings/"]'
  ];

  const links = document.querySelectorAll(selectors.join(","));
  const jobs = [];

  for (const link of links) {
    const title = cleanText(link.innerText || link.textContent);
    const url = link.href;

    if (!title || !url || !url.includes("naukri.com")) continue;

    const card = link.closest(
      "article, .srp-jobtuple-wrapper, .cust-job-tuple, li"
    ) || link.parentElement?.parentElement;

    const description = cleanText(card?.innerText || "");

    if (title.length < 3) continue;

    jobs.push({
      title: title.slice(0, 250),
      url: url.split("?")[0],
      company: "",
      location: "",
      description: description.slice(0, 1500),
      source: "Naukri",
      status: "Found",
      found_at: new Date().toISOString()
    });
  }

  const unique = new Map();

  for (const job of jobs) {
    if (!unique.has(job.url)) {
      unique.set(job.url, job);
    }
  }

  return Array.from(unique.values()).slice(0, 100);
}

async function saveCollectedJobs() {
  const collected = collectNaukriJobs();

  const existing = await chrome.storage.local.get("naukriJobs");
  const oldJobs = Array.isArray(existing.naukriJobs)
    ? existing.naukriJobs
    : [];

  const merged = new Map();

  for (const job of oldJobs) {
    if (job.url) merged.set(job.url, job);
  }

  for (const job of collected) {
    const old = merged.get(job.url);

    merged.set(job.url, {
      ...old,
      ...job,
      status: old?.status || "Found"
    });
  }

  await chrome.storage.local.set({
    naukriJobs: Array.from(merged.values()),
    naukriJobsUpdated: new Date().toISOString()
  });

  return collected.length;
}

function setInputValue(element, value) {
  if (!element || !value) return;

  const prototype = element.tagName === "TEXTAREA"
    ? HTMLTextAreaElement.prototype
    : HTMLInputElement.prototype;

  const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");

  if (descriptor?.set) {
    descriptor.set.call(element, value);
  } else {
    element.value = value;
  }

  element.dispatchEvent(new Event("input", { bubbles: true }));
  element.dispatchEvent(new Event("change", { bubbles: true }));
}

function autofillProfile(profile) {
  const fieldMap = {
    fullName: ["name", "full name", "candidate name"],
    email: ["email", "e-mail"],
    phone: ["mobile", "phone", "contact number"],
    profileLocation: ["current location", "location", "city"],
    profileExperience: ["experience", "total experience"],
    company: ["current company", "employer", "organization"],
    designation: ["designation", "current role", "job title"],
    skills: ["skills", "key skills"],
    notice: ["notice period", "availability"]
  };

  let filled = 0;

  const fields = document.querySelectorAll(
    "input:not([type=password]), textarea"
  );

  for (const field of fields) {
    const context = [
      field.name,
      field.id,
      field.placeholder,
      field.getAttribute("aria-label"),
      field.labels?.[0]?.innerText
    ].filter(Boolean).join(" ").toLowerCase();

    for (const [key, hints] of Object.entries(fieldMap)) {
      if (!profile[key]) continue;

      if (hints.some(hint => context.includes(hint))) {
        setInputValue(field, profile[key]);
        filled++;
        break;
      }
    }
  }

  return filled;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.action === "COLLECT_JOBS") {
    saveCollectedJobs()
      .then(count => sendResponse({
        message: `${count} jobs found on this page.`
      }))
      .catch(() => sendResponse({
        message: "Could not collect jobs from this page."
      }));

    return true;
  }

  if (message.action === "AUTOFILL") {
    const count = autofillProfile(message.profile || {});

    sendResponse({
      message: `${count} form fields filled. Please review all details before submitting.`
    });
  }
});

let scanTimer;

function scheduleScan() {
  clearTimeout(scanTimer);

  scanTimer = setTimeout(() => {
    saveCollectedJobs().catch(() => {});
  }, 1500);
}

scheduleScan();

const observer = new MutationObserver(scheduleScan);

observer.observe(document.documentElement, {
  childList: true,
  subtree: true
});

setTimeout(() => observer.disconnect(), 60000);
