const SERVER = "http://127.0.0.1:8000";

const dot = document.getElementById("dot");
const statusEl = document.getElementById("server-status");
const projectEl = document.getElementById("active-project");
const clipBtn = document.getElementById("clip-btn");
const projectInput = document.getElementById("project-input");
const setProjectBtn = document.getElementById("set-project-btn");
const toast = document.getElementById("toast");

function showToast(msg, isError = false) {
  toast.textContent = msg;
  toast.className = "toast" + (isError ? " error" : "");
  toast.style.display = "block";
  setTimeout(() => { toast.style.display = "none"; }, 2500);
}

async function checkServer() {
  try {
    const res = await fetch(`${SERVER}/project/active`, { signal: AbortSignal.timeout(2000) });
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    dot.className = "status-dot";
    statusEl.textContent = "Server running";
    projectEl.textContent = data.active_project || "default";
    clipBtn.disabled = false;
  } catch {
    dot.className = "status-dot offline";
    statusEl.textContent = "Server offline";
    projectEl.textContent = "—";
    clipBtn.disabled = true;
  }
}

async function getSelectedText() {
  return new Promise((resolve) => {
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      if (!tabs[0]) return resolve("");
      chrome.scripting.executeScript(
        { target: { tabId: tabs[0].id }, func: () => window.getSelection()?.toString() || "" },
        (results) => resolve(results?.[0]?.result || "")
      );
    });
  });
}

async function getPageContent() {
  return new Promise((resolve) => {
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      if (!tabs[0]) return resolve({ content: "", url: "", title: "" });
      const url = tabs[0].url || "";
      const title = tabs[0].title || "";
      chrome.scripting.executeScript(
        { target: { tabId: tabs[0].id }, func: () => document.body?.innerText || "" },
        (results) => resolve({ content: results?.[0]?.result || "", url, title })
      );
    });
  });
}

clipBtn.addEventListener("click", async () => {
  clipBtn.disabled = true;
  clipBtn.textContent = "Clipping...";
  try {
    const selected = await getSelectedText();
    const { content: pageText, url, title } = await getPageContent();
    const clipContent = selected.trim() || pageText;

    if (!clipContent) {
      showToast("Nothing to clip", true);
      return;
    }

    const res = await fetch(`${SERVER}/clip`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content: clipContent, url, title }),
      signal: AbortSignal.timeout(5000),
    });

    if (res.ok) {
      const data = await res.json();
      showToast(`Clipped to "${data.project}" ✓`);
    } else {
      showToast("Server error", true);
    }
  } catch (e) {
    showToast("Failed: " + e.message, true);
  } finally {
    clipBtn.disabled = false;
    clipBtn.textContent = "Clip Selection / Page";
  }
});

setProjectBtn.addEventListener("click", async () => {
  const name = projectInput.value.trim();
  if (!name) return;
  try {
    const res = await fetch(`${SERVER}/project/set`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
      signal: AbortSignal.timeout(3000),
    });
    if (res.ok) {
      projectEl.textContent = name;
      projectInput.value = "";
      showToast(`Project set to "${name}"`);
    }
  } catch {
    showToast("Could not set project", true);
  }
});

// Init
checkServer();
