/** Chat board client — talks to FastAPI backend */

let sessionId = null;
let lastPost = null;
let isLoading = false;
let chatState = "awaiting_topic";

const messagesEl = document.getElementById("messages");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const typingEl = document.getElementById("typing");
const typingTextEl = document.getElementById("typing-text");
const envStatusEl = document.getElementById("env-status");
const downloadBtn = document.getElementById("download-btn");
const newChatBtn = document.getElementById("new-chat-btn");

function formatMarkdown(text) {
  return text
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/_(.+?)_/g, "<em>$1</em>")
    .replace(/\n/g, "<br>");
}

function scrollToBottom() {
  requestAnimationFrame(() => {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  });
}

function updateInputHint(hint) {
  if (hint) {
    messageInput.placeholder = hint;
  }
}

function setTypingMessage(text) {
  typingTextEl.textContent = text;
}

function appendMessage(role, content, isPost = false) {
  const wrap = document.createElement("div");
  wrap.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = role === "user" ? "You" : "AI";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble" + (isPost ? " post-block" : "");
  bubble.innerHTML = formatMarkdown(content);

  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  scrollToBottom();
}

function setLoading(loading, typingMessage) {
  isLoading = loading;
  messageInput.disabled = loading;
  sendBtn.disabled = loading;
  typingEl.classList.toggle("hidden", !loading);
  if (typingMessage) {
    setTypingMessage(typingMessage);
  } else if (chatState === "awaiting_human_input") {
    setTypingMessage("Revising your post based on feedback…");
  } else {
    setTypingMessage("Researching and writing your post…");
  }
}

async function checkStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    envStatusEl.textContent = data.env_ok ? "Ready to generate" : "Setup needed — check .env";
    envStatusEl.className = "status-pill " + (data.env_ok ? "ok" : "bad");
  } catch {
    envStatusEl.textContent = "Server offline";
    envStatusEl.className = "status-pill bad";
  }
}

async function sendMessage(text) {
  if (!text.trim() || isLoading) return;

  const isRevision = chatState === "awaiting_human_input";
  appendMessage("user", text.trim());
  messageInput.value = "";
  setLoading(
    true,
    isRevision ? "Revising your post based on feedback…" : "Researching and writing your post…"
  );

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text.trim() }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      appendMessage("assistant", err.detail || "Something went wrong. Try again.");
      return;
    }

    const data = await res.json();
    sessionId = data.session_id;
    chatState = data.state;
    updateInputHint(data.input_hint);
    appendMessage("assistant", data.reply);

    if (data.post) {
      lastPost = data.post;
      downloadBtn.classList.remove("hidden");
    }

    if (chatState === "awaiting_topic") {
      lastPost = null;
      downloadBtn.classList.add("hidden");
    }

    if (!data.env_ok) {
      envStatusEl.textContent = "Setup needed — check .env";
      envStatusEl.className = "status-pill bad";
    }
  } catch {
    appendMessage("assistant", "Could not reach the server. Is it running?");
  } finally {
    setLoading(false);
    messageInput.focus();
    scrollToBottom();
  }
}

async function startNewChat() {
  setLoading(true, "Starting new conversation…");
  try {
    const res = await fetch("/api/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: "" }),
    });
    const data = await res.json();
    sessionId = data.session_id;
    chatState = data.state;
    updateInputHint(data.input_hint);
    messagesEl.innerHTML = "";
    lastPost = null;
    downloadBtn.classList.add("hidden");
    appendMessage("assistant", data.reply);
  } finally {
    setLoading(false);
  }
}

function downloadPost() {
  if (!lastPost) return;
  const blob = new Blob([lastPost], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "linkedin_post.md";
  a.click();
  URL.revokeObjectURL(url);
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(messageInput.value);
});

newChatBtn.addEventListener("click", startNewChat);
downloadBtn.addEventListener("click", downloadPost);

checkStatus();
startNewChat();
