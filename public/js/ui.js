// DOM rendering. All text goes through textContent, never innerHTML.

const WELCOME = "Hi! I'm AskBot. Ask me anything.";

const $ = (id) => document.getElementById(id);

export const elements = {
  log: $("messages"),
  scroller: $("scroller"),
  form: $("chat-form"),
  input: $("message-input"),
  send: $("send-btn"),
  clear: $("clear-btn"),
  counter: $("char-count"),
};

const MAX_INPUT_LINES_PX = 152;
let typingNode = null;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function scrollToBottom() {
  elements.scroller.scrollTop = elements.scroller.scrollHeight;
}

function messageNode(message) {
  const li = el("li", `message message--${message.role === "user" ? "user" : "bot"}`);
  li.dataset.id = message.id;
  li.append(el("p", "bubble", message.content));
  if (message.status === "failed") li.classList.add("is-failed");
  return li;
}

export function appendMessage(message) {
  elements.log.append(messageNode(message));
  scrollToBottom();
}

export function renderWelcome() {
  const li = messageNode({ id: "welcome", role: "assistant", content: WELCOME, status: "ok" });
  elements.log.prepend(li);
}

export function markMessage(id, status) {
  const node = elements.log.querySelector(`[data-id="${CSS.escape(id)}"]`);
  node?.classList.toggle("is-failed", status === "failed");
}

export function appendError(message, { canRetry, onRetry }) {
  const { error } = message;
  const li = el("li", "message message--error");
  li.setAttribute("role", "alert");
  li.dataset.errorFor = message.id;
  li.append(el("p", "error__text", error.message));
  if (error.requestId) li.append(el("p", "error__meta", `Reference: ${error.requestId}`));
  if (canRetry && error.retryable) {
    const button = el("button", "btn btn--ghost error__retry", "Retry");
    button.type = "button";
    button.addEventListener("click", () => onRetry(message.id));
    li.append(button);
  }
  elements.log.append(li);
  scrollToBottom();
}

export function removeError(id) {
  elements.log.querySelector(`[data-error-for="${CSS.escape(id)}"]`)?.remove();
}

export function showTyping() {
  if (typingNode) return;
  typingNode = el("li", "message message--typing");
  typingNode.setAttribute("role", "status");
  typingNode.append(el("span", "dots"), el("span", "", "AskBot is thinking…"));
  const dots = typingNode.firstChild;
  for (let i = 0; i < 3; i += 1) dots.append(el("span"));
  elements.log.append(typingNode);
  scrollToBottom();
}

export function hideTyping() {
  typingNode?.remove();
  typingNode = null;
}

export function clearMessages() {
  hideTyping();
  elements.log.replaceChildren();
  renderWelcome();
}

export function setBusy(busy) {
  elements.log.setAttribute("aria-busy", String(busy));
  elements.send.disabled = busy || elements.input.value.trim() === "";
}

export function autoGrow() {
  const { input } = elements;
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, MAX_INPUT_LINES_PX)}px`;
}

export function updateComposer({ busy, max }) {
  const length = elements.input.value.length;
  elements.counter.textContent = `${length} / ${max}`;
  elements.counter.classList.toggle("is-warning", length >= max * 0.9);
  elements.send.disabled = busy || elements.input.value.trim() === "";
}

export function resetInput() {
  elements.input.value = "";
  autoGrow();
}

export function focusInput() {
  elements.input.focus();
}
