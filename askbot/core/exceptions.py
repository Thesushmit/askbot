"""Exception hierarchies.

``AppError`` subclasses map to HTTP responses. ``ProviderError`` subclasses are raised by LLM
adapters and consumed by the router; their ``detail`` is for server logs only and is never sent
to clients.
"""


class ConfigError(Exception):
    """Raised at startup when the configuration cannot produce a working app."""


class AppError(Exception):
    """An error with a stable client-facing code, message and HTTP status."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    message: str = "Something went wrong on our side. Please try again."
    retryable: bool = True

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class RateLimitedError(AppError):
    status_code = 429
    code = "TOO_MANY_REQUESTS"
    message = "You're sending messages too fast. Please wait a few seconds."

    def __init__(self, retry_after: float = 1.0) -> None:
        super().__init__()
        self.retry_after = max(1, int(retry_after + 0.999))


class LLMTimeoutError(AppError):
    status_code = 504
    code = "LLM_TIMEOUT"
    message = "AskBot took too long to respond. Please try again."


class LLMBusyError(AppError):
    status_code = 503
    code = "LLM_BUSY"
    message = "AskBot is very busy right now. Please try again shortly."


class LLMUnavailableError(AppError):
    status_code = 503
    code = "LLM_UNAVAILABLE"
    message = "AskBot is having trouble thinking right now. Please try again in a moment."


class PersistenceError(Exception):
    """Raised by repositories on storage failure. Never fails a chat request."""


class ProviderError(Exception):
    """Base class for LLM provider failures."""

    def __init__(self, provider: str, model: str, detail: str = "") -> None:
        super().__init__(f"{provider}:{model} {detail}".strip())
        self.provider = provider
        self.model = model
        self.detail = detail


class ProviderTimeoutError(ProviderError):
    """Timeout or connection failure."""


class ProviderServerError(ProviderError):
    """Provider returned 5xx."""


class ProviderRateLimitError(ProviderError):
    """Provider returned 429."""

    def __init__(
        self, provider: str, model: str, detail: str = "", retry_after: float | None = None
    ) -> None:
        super().__init__(provider, model, detail)
        self.retry_after = retry_after


class ProviderAuthError(ProviderError):
    """Provider returned 401/403 (bad or missing key)."""


class ProviderRequestError(ProviderError):
    """Provider rejected the request (400/404, often a retired model ID)."""


class ProviderResponseError(ProviderError):
    """Provider returned 200 with a body we cannot use."""
