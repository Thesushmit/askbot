// Thin fetch wrapper: timeout, abort, and uniform error mapping.

const CLIENT_TIMEOUT_MS = 25_000; // longer than the server's 20s router deadline
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

export class ApiError extends Error {
  constructor({ code, message, retryable, requestId = null }) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.retryable = retryable;
    this.requestId = requestId;
  }
}

export class AbortedError extends Error {
  constructor() {
    super("Request aborted");
    this.name = "AbortedError";
  }
}

// The ?api= override exists for the two-process local setup and is honoured only on localhost,
// so a crafted link can never redirect a production user's messages elsewhere.
function apiBase() {
  if (!LOCAL_HOSTS.has(location.hostname)) return "";
  const override = new URLSearchParams(location.search).get("api");
  if (!override) return "";
  try {
    const url = new URL(override);
    return url.protocol === "http:" || url.protocol === "https:" ? url.origin : "";
  } catch {
    return "";
  }
}

const GENERIC_ERROR = "Something went wrong. Please try again.";

export async function sendMessage(message, history, sessionId, signal) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, CLIENT_TIMEOUT_MS);
  const onExternalAbort = () => controller.abort();
  if (signal.aborted) onExternalAbort();
  signal.addEventListener("abort", onExternalAbort, { once: true });

  try {
    let response;
    try {
      response = await fetch(`${apiBase()}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, history, session_id: sessionId }),
        signal: controller.signal,
      });
    } catch (err) {
      if (timedOut) {
        throw new ApiError({
          code: "CLIENT_TIMEOUT",
          message: "This is taking too long. Please try again.",
          retryable: true,
        });
      }
      if (err?.name === "AbortError") throw new AbortedError();
      throw new ApiError({
        code: "NETWORK",
        message: "Can't reach AskBot. Check your internet connection.",
        retryable: true,
      });
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      /* non-JSON body, e.g. a platform error page */
    }

    if (!response.ok) {
      const error = data?.error;
      throw new ApiError({
        code: error?.code ?? "HTTP_ERROR",
        message: typeof error?.message === "string" ? error.message : GENERIC_ERROR,
        retryable: error?.retryable ?? true,
        requestId: error?.request_id ?? response.headers.get("X-Request-ID"),
      });
    }
    if (typeof data?.reply !== "string") {
      throw new ApiError({ code: "BAD_RESPONSE", message: GENERIC_ERROR, retryable: true });
    }
    return { reply: data.reply };
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", onExternalAbort);
  }
}

// Best effort: tells the server to forget a session. Failures are irrelevant to the user.
export async function deleteSession(sessionId) {
  try {
    await fetch(`${apiBase()}/api/chat/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
  } catch {
    /* ignored on purpose */
  }
}
