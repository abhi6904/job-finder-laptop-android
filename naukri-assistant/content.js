
function normalize(text) {
  return (text || "").toLowerCase().replace(/\s+/g, " ").trim();
}

function getFieldLabel(element) {
  const parts = [
    element.getAttribute("aria-label"),
    element.getAttribute("placeholder"),
    element.name,
    element.id
  ];

  if (element.id) {
    const label = document.querySelector(
      `label[for="${CSS.escape(element.id)}"]`
    );
    if (label) parts.push(label.innerText);
  }

  const parentLabel = element.closest("label");
  if (parentLabel) parts.push(parentLabel.innerText);

  return normalize(parts.join(" "));
}

function fillField(element, value) {
  if (!value || element.disabled || element.readOnly) return false;

  const prototype = element.tagName === "TEXTAREA"
    ? HTMLTextAreaElement.prototype
    : HTMLInputElement.prototype;

  const setter = Object.getOwnPropertyDescriptor(
    prototype,
    "value"
  )?.set;

  if (!setter) return false;

  setter.call(element, value);

  element.dispatchEvent(
    new Event("input", { bubbles: true })
  );

  element.dispatchEvent(
    new Event("change", { bubbles: true })
  );

  return true;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type !== "NAUKRI_ASSISTANT_AUTOFILL") return;

  const data = message.data || {};

  const rules = [
    [/full.?name|candidate.?name|your.?name|name/, data.name],
    [/email|e-mail/, data.email],
    [/mobile|phone|contact.?number|telephone/, data.phone],
    [/current.?location|city|location/, data.location],
    [/total.?experience|work.?experience|experience/, data.experience],
    [/skills|key.?skills|technical.?skills/, data.skills],
    [/notice.?period|joining.?time|availability/, data.notice]
  ];

  let filled = 0;
  const used = new Set();

  const elements = document.querySelectorAll(
    "input:not([type=hidden]):not([type=password]), textarea"
  );

  for (const element of elements) {
    if (
      ["file", "submit", "button", "checkbox", "radio"].includes(
        element.type
      )
    ) continue;

    const label = getFieldLabel(element);

    for (const [pattern, value] of rules) {
      const key = pattern.toString();

      if (value && pattern.test(label) && !used.has(key)) {
        if (fillField(element, value)) {
          filled++;
          used.add(key);
        }
        break;
      }
    }
  }

  sendResponse({
    message: `Filled ${filled} matching field(s). Please review the details.`
  });

  return true;
});
