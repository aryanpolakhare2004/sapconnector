const chatWindow = document.getElementById("chat-window");
const form = document.getElementById("chat-form");
const input = document.getElementById("chat-input");
const clearButton = document.getElementById("clear-chat");

const STORAGE_KEY = "sapconnector_chat_v1";

// Persisted locally in this browser only (no backend storage) - keeps the
// conversation across page reloads. { role, content, trace } per turn.
let session = loadSession();

function loadSession() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveSession() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // localStorage unavailable/full - conversation simply won't persist.
  }
}

function addMessage(role, content, trace) {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  if (role === "assistant") {
    bubble.innerHTML = renderMarkdown(content);
  } else {
    bubble.textContent = content;
  }
  wrapper.appendChild(bubble);
  chatWindow.appendChild(wrapper);

  if (trace && trace.length > 0) {
    const traceHolder = document.createElement("div");
    traceHolder.innerHTML = renderTrace(trace);
    chatWindow.appendChild(traceHolder.firstElementChild);
  }

  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function renderSession() {
  chatWindow.innerHTML = "";
  for (const turn of session) {
    addMessage(turn.role, turn.content, turn.trace);
  }
}

renderSession();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;

  addMessage("user", message);
  const historyForRequest = session.map(({ role, content }) => ({ role, content }));
  session.push({ role: "user", content: message });
  saveSession();

  input.value = "";
  input.disabled = true;
  form.querySelector("button").disabled = true;

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, history: historyForRequest }),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${response.status}`);
    }

    const data = await response.json();
    addMessage("assistant", data.reply, data.trace);
    session.push({ role: "assistant", content: data.reply, trace: data.trace });
    saveSession();
  } catch (err) {
    addMessage("assistant", `Error: ${err.message}`);
  } finally {
    input.disabled = false;
    form.querySelector("button").disabled = false;
    input.focus();
  }
});

clearButton.addEventListener("click", () => {
  session = [];
  saveSession();
  chatWindow.innerHTML = "";
});
