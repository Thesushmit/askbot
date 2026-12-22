// State, events and orchestration. `state.messages` is the single source of truth.

import { AbortedError, ApiError, deleteSession, sendMessage } from "./api.js";
import * as store from "./store.js";
import * as ui from "./ui.js";

const MAX_CHARS = 2000;
const MAX_HISTORY_ITEMS = 20; // mirrors the server's validation limit

const state = {
  messages: store.load(),
  sessionId: store.getSessionId(),
  controller: null, // AbortController of the in-flight request, if any
};

const isBusy = () => state.controller !== null;
const lastMessage = () => state.messages[state.messages.length - 1];

function persist() {
  store.save(state.messages);
}

// Only successful turns are context: a failed message has no answer, so sending it would
// leave the model with two user turns in a row.
function historyBefore(message) {
  const index = state.messages.indexOf(message);
  return state.messages
    .slice(0, index)
    .filter((m) => m.status === "ok")
    .slice(-MAX_HISTORY_ITEMS)
    .map(({ role, content }) => ({ role, content }));
}

function toDisplayError(err) {
  if (err instanceof ApiError) {
    return { message: err.message, retryable: err.retryable, requestId: err.requestId };
  }
  return { message: "Something went wrong. Please try again.", retryable: true, requestId: null };
}

function showError(message) {
  ui.appendError(message, { canRetry: message === lastMessage(), onRetry: retry });
}

async function deliver(message) {
  const controller = new AbortController();
  state.controller = controller;
  message.status = "pending";
  delete message.error;
  persist();
  ui.markMessage(message.id, "pending");
  ui.showTyping();
  ui.setBusy(true);

  try {
    const { reply } = await sendMessage(
      message.content,
      historyBefore(message),
      state.sessionId,
      controller.signal,
    );
    if (state.controller !== controller) return; // chat was cleared meanwhile: drop the reply
    message.status = "ok";
    const bot = { id: store.newId(), role: "assistant", content: reply, status: "ok" };
    state.messages.push(bot);
    ui.markMessage(message.id, "ok");
    ui.appendMessage(bot);
  } catch (err) {
    if (err instanceof AbortedError || state.controller !== controller) return;
    message.status = "failed";
    message.error = toDisplayError(err);
    ui.markMessage(message.id, "failed");
    showError(message);
  } finally {
    if (state.controller === controller) {
      state.controller = null;
      ui.hideTyping();
      ui.setBusy(false);
      persist();
      ui.updateComposer({ busy: false, max: MAX_CHARS });
      ui.focusInput();
    }
  }
}

function retry(id) {
  const message = state.messages.find((m) => m.id === id);
  if (!message || message.status !== "failed" || isBusy()) return;
  ui.removeError(id);
  deliver(message);
}

function submit() {
  const text = ui.elements.input.value.trim();
  if (!text || text.length > MAX_CHARS || isBusy()) return;

  for (const m of state.messages) if (m.status === "failed") ui.removeError(m.id);
  const message = { id: store.newId(), role: "user", content: text, status: "pending" };
  state.messages.push(message);
  ui.appendMessage(message);
  ui.resetInput();
  ui.updateComposer({ busy: true, max: MAX_CHARS });
  deliver(message);
}

function clearChat() {
  if (state.messages.length > 0 && !confirm("Clear the whole conversation?")) return;
  state.controller?.abort();
  state.controller = null;
  const oldSession = state.sessionId;
  state.messages = [];
  store.clear();
  state.sessionId = store.resetSessionId();
  ui.clearMessages();
  ui.setBusy(false);
  ui.updateComposer({ busy: false, max: MAX_CHARS });
  ui.focusInput();
  deleteSession(oldSession); // fire and forget; never blocks or breaks the UI
}

function restore() {
  ui.renderWelcome();
  for (const message of state.messages) {
    // A request cut off by a page refresh never completed: offer a retry.
    if (message.status === "pending") {
      message.status = "failed";
      message.error = {
        message: "Your last message didn't go through.",
        retryable: true,
        requestId: null,
      };
    }
    ui.appendMessage(message);
    if (message.status === "failed") showError(message);
  }
  persist();
}

function bindEvents() {
  const { form, input, clear } = ui.elements;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });
  input.addEventListener("input", () => {
    ui.autoGrow();
    ui.updateComposer({ busy: isBusy(), max: MAX_CHARS });
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });
  clear.addEventListener("click", clearChat);
}

restore();
bindEvents();
ui.updateComposer({ busy: false, max: MAX_CHARS });
ui.focusInput();
