// CineScout Chat UI & Tool Trace Renderer
document.addEventListener("DOMContentLoaded", () => {
  const chatMessages = document.getElementById("chat-messages");
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-input");
  const sendBtn = document.getElementById("send-btn");

  // Client-side stateless history preserved across turns
  const history = [];

  // Parse simple markdown: images, bold text, links, and line breaks
  function renderMarkdown(text) {
    if (!text) return "";

    let html = text;

    // Convert markdown images: ![alt](url) -> styled poster images
    html = html.replace(/!\[(.*?)\]\((https?:\/\/image\.tmdb\.org\/[^\s)]+)\)/g, (match, alt, url) => {
      return `<div class="poster-container"><img class="movie-poster" src="${url}" alt="${alt}" title="${alt}" loading="lazy" onerror="this.parentElement.style.display='none'"></div>`;
    });

    // Convert any other generic markdown images
    html = html.replace(/!\[(.*?)\]\((https?:\/\/[^\s)]+)\)/g, (match, alt, url) => {
      return `<div class="poster-container"><img class="movie-poster" src="${url}" alt="${alt}" loading="lazy" onerror="this.parentElement.style.display='none'"></div>`;
    });

    // Bold text: **text**
    html = html.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");

    // Markdown links: [text](url)
    html = html.replace(/\[(.*?)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');

    // Bullet points: * or -
    const lines = html.split("\n");
    let inList = false;
    const processedLines = [];

    for (const line of lines) {
      const trimmed = line.trim();
      if (trimmed.startsWith("* ") || trimmed.startsWith("- ")) {
        if (!inList) {
          processedLines.push("<ul>");
          inList = true;
        }
        processedLines.push(`<li>${trimmed.substring(2)}</li>`);
      } else {
        if (inList) {
          processedLines.push("</ul>");
          inList = false;
        }
        if (trimmed) {
          processedLines.push(`<p>${line}</p>`);
        }
      }
    }
    if (inList) processedLines.push("</ul>");

    return processedLines.join("");
  }

  // Build the collapsible "Tools used" panel from the server execution trace
  function createToolsPanel(trace) {
    if (!trace || trace.length === 0) return null;

    const details = document.createElement("details");
    details.className = "tools-panel";

    const summary = document.createElement("summary");
    summary.className = "tools-summary";
    summary.innerHTML = `<span>🛠️</span> <span>Tools used (${trace.length})</span>`;
    details.appendChild(summary);

    const content = document.createElement("div");
    content.className = "tools-content";

    trace.forEach((call) => {
      const card = document.createElement("div");
      card.className = "tool-card";

      const header = document.createElement("div");
      header.className = "tool-header";

      const toolName = document.createElement("span");
      toolName.className = "tool-name";
      toolName.textContent = call.tool || "unknown_tool";
      header.appendChild(toolName);
      card.appendChild(header);

      if (call.args && Object.keys(call.args).length > 0) {
        const argsEl = document.createElement("pre");
        argsEl.className = "tool-args";
        argsEl.textContent = JSON.stringify(call.args, null, 2);
        card.appendChild(argsEl);
      }

      const previewEl = document.createElement("div");
      previewEl.className = "tool-preview";
      previewEl.textContent = call.result_preview || "Completed";
      card.appendChild(previewEl);

      content.appendChild(card);
    });

    details.appendChild(content);
    return details;
  }

  // Scroll chat area smoothly to bottom
  function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  // Append a message bubble to the chat container
  function appendMessage(role, text, trace = null) {
    const msgDiv = document.createElement("div");
    msgDiv.className = `message ${role}-message`;

    const contentDiv = document.createElement("div");
    contentDiv.className = "message-content";

    if (role === "user") {
      contentDiv.textContent = text;
    } else {
      contentDiv.innerHTML = renderMarkdown(text);
      if (trace && trace.length > 0) {
        const toolsPanel = createToolsPanel(trace);
        if (toolsPanel) {
          contentDiv.appendChild(toolsPanel);
        }
      }
    }

    msgDiv.appendChild(contentDiv);
    chatMessages.appendChild(msgDiv);
    scrollToBottom();
  }

  // Display animated loading typing indicator
  function showThinking() {
    const thinkingDiv = document.createElement("div");
    thinkingDiv.id = "thinking-indicator";
    thinkingDiv.className = "message assistant-message";

    const contentDiv = document.createElement("div");
    contentDiv.className = "message-content thinking";
    contentDiv.innerHTML = `
      <div class="dot"></div>
      <div class="dot"></div>
      <div class="dot"></div>
    `;

    thinkingDiv.appendChild(contentDiv);
    chatMessages.appendChild(thinkingDiv);
    scrollToBottom();
  }

  // Remove thinking indicator
  function hideThinking() {
    const el = document.getElementById("thinking-indicator");
    if (el) el.remove();
  }

  // Handle form submission and API call
  async function sendMessage(text) {
    const message = text.trim();
    if (!message) return;

    // Append user message
    appendMessage("user", message);
    history.push({ role: "user", content: message });

    // Lock input UI
    chatInput.value = "";
    chatInput.disabled = true;
    sendBtn.disabled = true;
    showThinking();

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: message,
          history: history,
        }),
      });

      hideThinking();

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const errorMsg = errorData.error || `Server error (${response.status})`;
        appendMessage("assistant", `⚠️ **Error:** ${errorMsg}`);
        return;
      }

      const data = await response.json();
      const answer = data.answer || "No response generated.";
      const trace = data.trace || [];

      // Append assistant answer and collapsible tools panel
      appendMessage("assistant", answer, trace);
      history.push({ role: "assistant", content: answer });
    } catch (err) {
      hideThinking();
      appendMessage("assistant", `⚠️ **Network error:** Could not reach the server (${err.message})`);
    } finally {
      chatInput.disabled = false;
      sendBtn.disabled = false;
      chatInput.focus();
      scrollToBottom();
    }
  }

  // Form submit handler
  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(chatInput.value);
  });

  // Suggestion pill click handlers
  document.querySelectorAll(".pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      const query = pill.getAttribute("data-query");
      if (query) {
        sendMessage(query);
      }
    });
  });
});
