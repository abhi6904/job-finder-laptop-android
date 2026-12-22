
const fields = [
  "name",
  "email",
  "phone",
  "location",
  "experience",
  "skills",
  "notice"
];

const status = document.getElementById("status");

// Load saved details
chrome.storage.local.get(fields, (data) => {
  fields.forEach((field) => {
    document.getElementById(field).value = data[field] || "";
  });
});

// Save details locally
document.getElementById("save").addEventListener("click", async () => {
  const data = {};

  fields.forEach((field) => {
    data[field] = document.getElementById(field).value.trim();
  });

  await chrome.storage.local.set(data);

  status.textContent = "Your details have been saved!";
});

// Autofill current Naukri page
document.getElementById("fill").addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({
    active: true,
    currentWindow: true
  });

  if (!tab || !tab.url || !tab.url.includes("naukri.com")) {
    status.textContent = "Please open a Naukri job page first.";
    return;
  }

  const data = await chrome.storage.local.get(fields);

  chrome.tabs.sendMessage(
    tab.id,
    {
      type: "NAUKRI_ASSISTANT_AUTOFILL",
      data: data
    },
    (response) => {
      if (chrome.runtime.lastError) {
        status.textContent =
          "Refresh the Naukri page and try again.";
        return;
      }

      status.textContent =
        response?.message || "Autofill completed.";
    }
  );
});
