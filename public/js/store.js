// sessionStorage persistence. Every access is guarded: storage can be disabled or full,
// in which case we silently fall back to memory only.

const MESSAGES_KEY = "askbot:v1:messages";
const SESSION_KEY = "askbot:v1:session";

let memorySessionId = null;

function read(key) {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key, value) {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    /* memory-only fallback */
  }
}

function remove(key) {
  try {
    sessionStorage.removeItem(key);
  } catch {
    /* nothing to do */
  }
}

export function newId() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID();
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function load() {
  try {
    const parsed = JSON.parse(read(MESSAGES_KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter(isValidMessage) : [];
  } catch {
    return [];
  }
}

function isValidMessage(m) {
  return (
    m &&
    typeof m.id === "string" &&
    (m.role === "user" || m.role === "assistant") &&
    typeof m.content === "string" &&
    ["ok", "pending", "failed"].includes(m.status)
  );
}

export function save(messages) {
  write(MESSAGES_KEY, JSON.stringify(messages));
}

export function clear() {
  remove(MESSAGES_KEY);
}

export function getSessionId() {
  const existing = read(SESSION_KEY) ?? memorySessionId;
  if (existing) return existing;
  return resetSessionId();
}

export function resetSessionId() {
  memorySessionId = newId();
  write(SESSION_KEY, memorySessionId);
  return memorySessionId;
}
