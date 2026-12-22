
// Naukri Login Assistant - Job collection and form assistance

function collectNaukriJobs() {
  const links = document.querySelectorAll(
    'a[href*="job-listings-"], a[href*="/job-listings/"]'
  );

  const jobs = [];

  links.forEach(link => {
    const title = link.innerText.trim();
    const url = link.href;

    if (!title || title.length < 3) return;

    const card = link.closest(
      ".srp-jobtuple-wrapper, .cust-job-tuple, article"
    ) || link.parentElement?.parentElement;

    if (!card) return;

    const details = card.innerText.trim();

    if (!jobs.some(job => job.url === url)) {
      jobs.push({
        title,
        url,
        details: details.substring(0, 2000),
        source: "Naukri",
        status: "Found"
      });
    }
  });

  chrome.storage.local.set({
    naukriJobs: jobs,
    naukriJobsUpdated: new Date().toISOString()
  });
}

// Match application fields using labels, names and placeholders.
function fillNaukriForm(profile) {
  const mappings = [
    ["fullName", ["name", "full name", "candidate name"]],
    ["email", ["email", "e-mail"]],
    ["phone", ["phone", "mobile", "contact number"]],
    ["profileLocation", ["location", "current city"]],
    ["profileExperience", ["experience", "total experience"]],
    ["company", ["company", "current employer"]],
    ["designation", ["designation", "current role"]],
    ["skills", ["skills", "key skills"]],
    ["notice", ["notice period"]]
  ];

  const fields = document.querySelectorAll(
    "input:not([type=password]), textarea"
  );

  let filled = 0;

  fields.forEach(field => {
    if (field.disabled || field.readOnly) return;

    const searchableText = [
      field.name,
      field.id,
      field.placeholder,
      field.getAttribute("aria-label"),
      field.labels ? Array.from(field.labels).map(l => l.innerText).join(" ") : ""
    ].join(" ").toLowerCase();

    for (const [profileKey, keywords] of mappings) {
      const value = profile[profileKey];

      if (!value) continue;

      if (keywords.some(keyword => searchableText.includes(keyword))) {
        const setter = Object.getOwnPropertyDescriptor(
          field instanceof HTMLTextAreaElement
            ? HTMLTextAreaElement.prototype
            : HTMLInputElement.prototype,
          "value"
        )?.set;

        if (setter) {
          setter.call(field, value);
          field.dispatchEvent(new Event("input", { bubbles: true }));
          field.dispatchEvent(new Event("change", { bubbles: true }));
          filled++;
        }

        break;
      }
    }
  });

  return filled;
}

// Receive autofill request from the extension popup.
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "NAUKRI_ASSISTANT_AUTOFILL") {
    const filled = fillNaukriForm(message.profile || {});

    sendResponse({
      success: true,
      message: `${filled} form fields filled. Please review all details.`
    });
  }
});

// Collect visible listings on job-search pages.
collectNaukriJobs();

let scanTimer;

const observer = new MutationObserver(() => {
  clearTimeout(scanTimer);
  scanTimer = setTimeout(collectNaukriJobs, 1500);
});

observer.observe(document.body, {
  childList: true,
  subtree: true
});

setTimeout(() => observer.disconnect(), 60000);
