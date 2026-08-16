const chatWindow = document.getElementById("chat-window");
const form = document.getElementById("chat-form");
const input = document.getElementById("chat-input");
const newChatButton = document.getElementById("new-chat");
const conversationList = document.getElementById("conversation-list");
const conversationTitle = document.getElementById("conversation-title");
const sidebar = document.getElementById("sidebar");
const sidebarToggle = document.getElementById("sidebar-toggle");

const STORAGE_KEY = "sapconnector_conversations_v1";
const LEGACY_STORAGE_KEY = "sapconnector_chat_v1"; // single-conversation format, pre-sidebar

let state = loadState();
let activeId = state.activeId;

function uid() {
  return `c_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    // fall through to fresh/migrated state below
  }

  // Migrate the old flat single-conversation format, if present.
  try {
    const legacyRaw = localStorage.getItem(LEGACY_STORAGE_KEY);
    if (legacyRaw) {
      const messages = JSON.parse(legacyRaw);
      if (Array.isArray(messages) && messages.length > 0) {
        const id = uid();
        const migrated = {
          conversations: {
            [id]: {
              id,
              title: deriveTitle(messages),
              createdAt: Date.now(),
              updatedAt: Date.now(),
              messages,
            },
          },
          activeId: id,
        };
        localStorage.removeItem(LEGACY_STORAGE_KEY);
        return migrated;
      }
      localStorage.removeItem(LEGACY_STORAGE_KEY);
    }
  } catch {
    // ignore malformed legacy data
  }

  return { conversations: {}, activeId: null };
}

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // localStorage unavailable/full - conversations simply won't persist.
  }
}

function deriveTitle(messages) {
  const firstUser = messages.find((m) => m.role === "user");
  if (!firstUser) return "New chat";
  const text = firstUser.content.trim().replace(/\s+/g, " ");
  return text.length > 48 ? text.slice(0, 48) + "…" : text || "New chat";
}

function activeConversation() {
  return state.conversations[activeId] || null;
}

function createConversation() {
  const id = uid();
  state.conversations[id] = {
    id,
    title: "New chat",
    createdAt: Date.now(),
    updatedAt: Date.now(),
    messages: [],
  };
  activeId = id;
  state.activeId = id;
  saveState();
  renderSidebar();
  renderActiveConversation();
  input.focus();
}

function switchConversation(id) {
  if (id === activeId) return;
  activeId = id;
  state.activeId = id;
  saveState();
  renderSidebar();
  renderActiveConversation();
}

function deleteConversation(id) {
  delete state.conversations[id];
  if (activeId === id) {
    const remaining = Object.values(state.conversations).sort((a, b) => b.updatedAt - a.updatedAt);
    activeId = remaining.length ? remaining[0].id : null;
    state.activeId = activeId;
  }
  saveState();
  renderSidebar();
  renderActiveConversation();
}

function renameConversation(id) {
  const conv = state.conversations[id];
  if (!conv) return;
  const next = window.prompt("Rename chat", conv.title);
  if (next && next.trim()) {
    conv.title = next.trim().slice(0, 80);
    saveState();
    renderSidebar();
    if (id === activeId) conversationTitle.textContent = conv.title;
  }
}

function renderSidebar() {
  const convs = Object.values(state.conversations).sort((a, b) => b.updatedAt - a.updatedAt);
  conversationList.innerHTML = "";

  for (const conv of convs) {
    const item = document.createElement("div");
    item.className = "conversation-item" + (conv.id === activeId ? " active" : "");

    const titleSpan = document.createElement("span");
    titleSpan.className = "conversation-item-title";
    titleSpan.textContent = conv.title;
    titleSpan.addEventListener("click", () => switchConversation(conv.id));

    const actions = document.createElement("span");
    actions.className = "conversation-item-actions";

    const renameBtn = document.createElement("button");
    renameBtn.type = "button";
    renameBtn.textContent = "✎";
    renameBtn.title = "Rename";
    renameBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      renameConversation(conv.id);
    });

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.textContent = "×";
    deleteBtn.title = "Delete";
    deleteBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (window.confirm(`Delete "${conv.title}"?`)) deleteConversation(conv.id);
    });

    actions.appendChild(renameBtn);
    actions.appendChild(deleteBtn);
    item.appendChild(titleSpan);
    item.appendChild(actions);
    conversationList.appendChild(item);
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

function renderActiveConversation() {
  chatWindow.innerHTML = "";
  const conv = activeConversation();
  conversationTitle.textContent = conv ? conv.title : "SAP Connector";
  if (!conv) return;
  for (const turn of conv.messages) {
    addMessage(turn.role, turn.content, turn.trace);
  }
}

if (!activeConversation()) {
  createConversation();
} else {
  renderSidebar();
  renderActiveConversation();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;

  const conv = activeConversation();
  addMessage("user", message);
  const historyForRequest = conv.messages.map(({ role, content }) => ({ role, content }));
  conv.messages.push({ role: "user", content: message });
  const isFirstMessage = conv.messages.length === 1;
  if (isFirstMessage) {
    conv.title = deriveTitle(conv.messages);
    conversationTitle.textContent = conv.title;
  }
  conv.updatedAt = Date.now();
  saveState();
  renderSidebar();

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
    conv.messages.push({ role: "assistant", content: data.reply, trace: data.trace });
    conv.updatedAt = Date.now();
    saveState();
    renderSidebar();
  } catch (err) {
    addMessage("assistant", `Error: ${err.message}`);
  } finally {
    input.disabled = false;
    form.querySelector("button").disabled = false;
    input.focus();
  }
});

newChatButton.addEventListener("click", () => createConversation());

sidebarToggle.addEventListener("click", () => {
  sidebar.classList.toggle("collapsed");
});
