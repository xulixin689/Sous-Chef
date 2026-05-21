const chatMessages = document.getElementById("chat-messages");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const activityLog = document.getElementById("activity-log");
const memoryInspectorButton = document.getElementById("memory-inspector-button");
const memorySummary = document.getElementById("memory-summary");
const ragDebugForm = document.getElementById("rag-debug-form");
const ragCorpus = document.getElementById("rag-corpus");
const ragQuery = document.getElementById("rag-query");
const ragResults = document.getElementById("rag-results");
const toolResult = document.getElementById("tool-result");
const toolStartTimer = document.getElementById("tool-start-timer");
const toolQueryTimers = document.getElementById("tool-query-timers");
const toolSetOven = document.getElementById("tool-set-oven");
const toolFreeOven = document.getElementById("tool-free-oven");
const toolOccupyBurner = document.getElementById("tool-occupy-burner");
const toolFreeBurner = document.getElementById("tool-free-burner");
const toolSetBurners = document.getElementById("tool-set-burners");
const toolQueryEquipment = document.getElementById("tool-query-equipment");

const socket = new WebSocket("ws://localhost:8000/ws/default");

let activeAssistantMessage = null;

function appendMessage(role, text) {
  const message = document.createElement("div");
  message.className = `message ${role}`;
  message.textContent = text;
  chatMessages.appendChild(message);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return message;
}

function appendActivity(message) {
  const item = document.createElement("li");
  item.textContent = message;
  activityLog.appendChild(item);
  activityLog.scrollTop = activityLog.scrollHeight;
}

function renderRagResults(corpus, results) {
  if (!results.length) {
    ragResults.textContent = `No ${corpus} matches found.`;
    return;
  }

  ragResults.innerHTML = "";

  results.forEach((result) => {
    const card = document.createElement("div");
    card.className = "rag-result-card";

    const title = document.createElement("strong");
    title.textContent = result.title;

    const meta = document.createElement("div");
    meta.className = "rag-result-meta";
    meta.textContent = `Score: ${result.score.toFixed(3)} | ${result.citation}`;

    const snippet = document.createElement("p");
    snippet.className = "rag-result-snippet";
    snippet.textContent = result.text.slice(0, 220);

    card.appendChild(title);
    card.appendChild(meta);
    card.appendChild(snippet);
    ragResults.appendChild(card);
  });
}

socket.addEventListener("open", () => {
  appendActivity("[System] Connected to local server");
});

socket.addEventListener("close", () => {
  appendActivity("[System] Disconnected from server");
});

socket.addEventListener("message", (event) => {
  const payload = JSON.parse(event.data);

  if (payload.type === "activity") {
    appendActivity(payload.message);
    return;
  }

  if (payload.type === "token") {
    if (!activeAssistantMessage) {
      activeAssistantMessage = appendMessage("assistant", "");
    }
    activeAssistantMessage.textContent += payload.text;
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return;
  }

  if (payload.type === "done") {
    activeAssistantMessage = null;
    appendActivity("[System] Assistant response complete");
    return;
  }

  if (payload.type === "memory_summary") {
    memorySummary.textContent = payload.summary;
    appendActivity("[System] Memory inspector response received");
    return;
  }

  if (payload.type === "rag_results") {
    renderRagResults(payload.corpus, payload.results);
    return;
  }

  if (payload.type === "tool_result") {
    toolResult.textContent = JSON.stringify(payload.result, null, 2);
    return;
  }

  if (payload.type === "error") {
    appendActivity(`[Error] ${payload.message}`);
  }
});

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();

  const text = chatInput.value.trim();
  if (!text) {
    return;
  }

  appendMessage("user", text);
  activeAssistantMessage = null;
  socket.send(JSON.stringify({ type: "user_message", text }));
  chatInput.value = "";
  chatInput.focus();
});

memoryInspectorButton.addEventListener("click", () => {
  socket.send(JSON.stringify({ type: "memory_inspector" }));
});

ragDebugForm.addEventListener("submit", (event) => {
  event.preventDefault();

  const query = ragQuery.value.trim();
  if (!query) {
    return;
  }

  socket.send(
    JSON.stringify({
      type: "debug_retrieve",
      corpus: ragCorpus.value,
      query,
    })
  );
});

toolStartTimer.addEventListener("click", () => {
  socket.send(
    JSON.stringify({
      type: "debug_start_timer",
      name: "pasta boiling",
      duration_seconds: 10,
      dish_id: "pasta",
      step_id: "step_007",
      step_label: "Boil pasta",
    })
  );
});

toolQueryTimers.addEventListener("click", () => {
  socket.send(JSON.stringify({ type: "debug_query_timers" }));
});

toolSetOven.addEventListener("click", () => {
  socket.send(
    JSON.stringify({
      type: "debug_set_oven",
      status: "preheating",
      temp_f: 425,
      dish_id: "roast_chicken",
      step_id: "step_004",
      step_label: "Preheat oven",
    })
  );
});

toolFreeOven.addEventListener("click", () => {
  socket.send(JSON.stringify({ type: "debug_free_oven" }));
});

toolOccupyBurner.addEventListener("click", () => {
  socket.send(
    JSON.stringify({
      type: "debug_occupy_burner",
      burner_id: 1,
      dish_id: "pasta",
      step_id: "step_007",
      step_label: "Boil pasta",
    })
  );
});

toolFreeBurner.addEventListener("click", () => {
  socket.send(JSON.stringify({ type: "debug_free_burner", burner_id: 1 }));
});

toolSetBurners.addEventListener("click", () => {
  socket.send(JSON.stringify({ type: "debug_set_burner_count", count: 2 }));
});

toolQueryEquipment.addEventListener("click", () => {
  socket.send(JSON.stringify({ type: "debug_query_equipment" }));
});
