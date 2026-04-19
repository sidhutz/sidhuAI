const state = {
  config: null,
  recognition: null,
  listening: false,
  awake: false,
};

const resultEl = document.getElementById("result");
const statusText = document.getElementById("statusText");
const hotwordText = document.getElementById("hotwordText");
const orbButton = document.getElementById("orbButton");
const voiceToggle = document.getElementById("voiceToggle");
const commandInput = document.getElementById("commandInput");
const commandForm = document.getElementById("commandForm");
const clearHistory = document.getElementById("clearHistory");
const assistantTitle = document.getElementById("assistantTitle");

function setStatus(text) {
  statusText.textContent = text;
}

function speak(text) {
  if (!("speechSynthesis" in window) || !text) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1;
  utterance.pitch = 1;
  window.speechSynthesis.speak(utterance);
}

function addCard(title, body, extra = "") {
  const card = document.createElement("article");
  card.className = "card";
  card.innerHTML = `
    <strong>${title}</strong>
    <div>${body}</div>
    <div class="timestamp">${new Date().toLocaleString()}</div>
    ${extra}
  `;
  resultEl.prepend(card);
}

function renderItems(action, data) {
  if (!data) return "";

  if (action === "weather") {
    return `
      <div>Location: ${data.location}</div>
      <div>Temperature: ${data.temperature}°C</div>
      <div>Wind Speed: ${data.wind_speed} km/h</div>
      <div>Today: ${data.today_min}°C to ${data.today_max}°C</div>
    `;
  }

  if (action === "trading_news" || action === "news") {
    return data.map((item) => `
      <div class="card">
        <strong>${item.title ?? "Untitled"}</strong>
        <div>${item.source ?? item.pubDate ?? ""}</div>
        ${item.summary ? `<p>${item.summary}</p>` : ""}
        ${item.url || item.link ? `<a href="${item.url ?? item.link}" target="_blank">Open article</a>` : ""}
      </div>
    `).join("");
  }

  if (action === "code") {
    return `<pre><code>${data.code.replace(/</g, "&lt;").replace(/>/g, "&gt;")}</code></pre>`;
  }

  if (action === "memory_search") {
    return data.map((item) => `
      <div class="card">
        <strong>Memory #${item.id}</strong>
        <div>${item.text}</div>
        <div class="timestamp">${item.created_at}</div>
      </div>
    `).join("");
  }

  return "";
}
async function sendCommand(command) {
  if (!command.trim()) return;
  setStatus(`Running: ${command}`);
  try {
    const response = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command }),
    });
    const payload = await response.json();
    addCard("Sidhu", `<p>${payload.reply}</p>${renderItems(payload.action, payload.data)}`);
    setStatus(payload.reply);
    speak(payload.reply);
  } catch (error) {
    addCard("Error", `<p>${error.message}</p>`);
    setStatus("Something went wrong.");
  }
}

function setupSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    setStatus("Voice recognition is not supported in this browser. Use Microsoft Edge or Chrome.");
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = "en-US";

  recognition.onstart = () => {
    state.listening = true;
    orbButton.classList.add("listening");
    voiceToggle.textContent = "Stop Listening";
    setStatus("Listening for hotword...");
  };

  recognition.onend = () => {
    state.listening = false;
    orbButton.classList.remove("listening");
    voiceToggle.textContent = "Start Listening";
    if (state.awake) {
      state.awake = false;
    }
  };

  recognition.onresult = (event) => {
    let transcript = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      transcript += event.results[i][0].transcript;
    }
    const heard = transcript.trim().toLowerCase();
    if (!heard) return;

    if (!state.awake && heard.includes(state.config.hotword.toLowerCase())) {
      state.awake = true;
      setStatus("Hotword detected. Tell me your command.");
      speak("Yes, I am listening.");
      return;
    }

    if (state.awake && event.results[event.results.length - 1].isFinal) {
      state.awake = false;
      const clean = transcript.replace(new RegExp(state.config.hotword, "ig"), "").trim();
      commandInput.value = clean;
      sendCommand(clean);
    }
  };

  recognition.onerror = (event) => {
    setStatus(`Voice error: ${event.error}`);
  };

  state.recognition = recognition;
}

async function loadConfig() {
  const response = await fetch("/api/config");
  state.config = await response.json();
  assistantTitle.textContent = `${state.config.assistant_name} AI`;
  hotwordText.textContent = `Hotword: "${state.config.hotword}"`;
}

voiceToggle.addEventListener("click", () => {
  if (!state.recognition) return;
  if (state.listening) {
    state.recognition.stop();
  } else {
    state.recognition.start();
  }
});

orbButton.addEventListener("click", () => {
  voiceToggle.click();
});

commandForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendCommand(commandInput.value);
  commandInput.value = "";
});

document.querySelectorAll("[data-command]").forEach((button) => {
  button.addEventListener("click", () => {
    const command = button.getAttribute("data-command") || "";
    commandInput.value = command;
    sendCommand(command);
  });
});

clearHistory.addEventListener("click", () => {
  resultEl.innerHTML = "";
});

window.addEventListener("DOMContentLoaded", async () => {
  await loadConfig();
  setupSpeechRecognition();
  addCard("Welcome", `
    <p>Say <strong>${state.config.hotword}</strong> and then speak your command.</p>
    <p>You can also type commands for weather, news, memory, apps, websites, and YouTube.</p>
  `);
});
