"""Plain-language failure handling shared by the agents, the workflow and the UI.

Three rules:
1. A failure must never crash the app, and never look like success. "The scan could not
   run" is different from "the scan found nothing".
2. People get a short explanation and what to try next.
3. Provider error text can echo parts of an API key, so we only ever use the exception
   *type*. The one exception is `UserFacingError`: messages we wrote ourselves.
"""

import asyncio

from algoninja.config import settings

# Time limits. Without them an unresponsive service freezes the app (OpenAI's own default
# is ten minutes).
MODEL_TIMEOUT_SECONDS = 60  # one LLM call
MODEL_RETRIES = 2  # extra tries after a timeout or a temporary error
BUILD_TIMEOUT_SECONDS = 45  # starting the MCP market-data server
AGENT_TIMEOUT_SECONDS = 120  # one whole agent answer
RESEARCH_TIMEOUT_SECONDS = 180  # one symbol's research report


class UserFacingError(Exception):
    """An error whose message is safe to show as it is."""


class AgentTimeout(UserFacingError):
    """An agent or service did not finish in time and was stopped."""


class MissingCredentials(UserFacingError):
    """A required API key or setting is not configured."""


class PublicDemoRestricted(UserFacingError):
    """The feature is turned off because this is the public replay-only demo."""


PUBLIC_DEMO_MESSAGE = ("This is the public demo, so only Demo replay is available. Live data, "
                       "paper orders, research and the AI assistant are turned off here.")


def refuse_on_public_demo() -> None:
    """Raise PublicDemoRestricted when PUBLIC_DEMO=true. Called before anything live."""
    if settings.public_demo:
        raise PublicDemoRestricted(PUBLIC_DEMO_MESSAGE)


# (exception class names, what to tell the person). Matched against the whole class
# hierarchy by name, so we do not have to import every provider's library here.
_EXPLANATIONS = [
    (("RateLimitError", "UsageLimitExceededError", "TooManyRequests"),
     "A service is limiting requests or its quota is used up. Wait a minute and try again."),
    (("AuthenticationError", "PermissionDeniedError", "InvalidAPIKeyError",
      "MissingAPIKeyError", "ForbiddenError"),
     "A service rejected the API key. Check the keys in .env (values are never shown)."),
    (("APITimeoutError", "TimeoutError", "ReadTimeout", "ConnectTimeout", "TimeoutException"),
     "A service took too long to respond. Try again."),
    (("APIConnectionError", "ConnectionError", "ConnectError", "NameResolutionError"),
     "Could not reach a service. Check the internet connection and try again."),
    (("InternalServerError", "APIStatusError", "ServiceUnavailable", "APIError"),
     "A service had a temporary problem. Try again shortly."),
    (("GraphRecursionError",),
     "The agent used too many steps without finishing and was stopped. Try a narrower question."),
    (("OperationalError", "DatabaseError"),
     "The local trade journal could not be read or written."),
]

GENERIC = "Something unexpected went wrong. Nothing was changed. Try again, or use Demo replay."


def explain_failure(error: BaseException) -> str:
    """Return a plain-language explanation that never includes the error's own text."""
    if isinstance(error, UserFacingError):
        return str(error)

    # Errors that cross a TaskGroup (such as the MCP client) arrive wrapped in a group.
    inner = getattr(error, "exceptions", None)
    if inner:
        return explain_failure(inner[0])

    names = {cls.__name__ for cls in type(error).__mro__}
    for keys, text in _EXPLANATIONS:
        if names & set(keys):
            return text
    return GENERIC


async def with_deadline(awaitable, seconds: float, what: str):
    """Await `awaitable`, but stop it and raise AgentTimeout after `seconds`."""
    try:
        return await asyncio.wait_for(awaitable, timeout=seconds)
    except TimeoutError as error:
        raise AgentTimeout(
            f"{what} did not finish within {seconds:.0f} seconds and was stopped. Try again."
        ) from error


def service_status() -> dict[str, bool]:
    """Which services are configured. Says nothing about the values."""
    return {
        "OpenAI": bool(settings.openai_api_key.get_secret_value() and settings.openai_model),
        "Tavily": bool(settings.tavily_api_key.get_secret_value()),
        "Alpaca": bool(settings.alpaca_api_key.get_secret_value()
                       and settings.alpaca_secret_key.get_secret_value()),
    }


def check_credentials(*services: str) -> None:
    """Raise MissingCredentials (with a clear message) if a needed service is not set up.

    On the public demo every service counts as unavailable, so no agent can start there.
    """
    refuse_on_public_demo()
    status = service_status()
    missing = [name for name in services if not status[name]]
    if missing:
        raise MissingCredentials(
            f"Not configured: {', '.join(missing)}. Add the key to .env and restart the app. "
            "Demo replay works without any keys."
        )


BROKER_TIMEOUT_SECONDS = 15


def with_request_timeout(client, seconds: int = BROKER_TIMEOUT_SECONDS):
    """Give an Alpaca client a default HTTP timeout.

    alpaca-py sends requests without one, so a stalled connection would hang forever.
    We wrap the client's own session so every call gets a timeout unless it sets one.
    """
    session = client._session
    original_request = session.request

    def request_with_timeout(method, url, **options):
        options.setdefault("timeout", seconds)
        return original_request(method, url, **options)

    session.request = request_with_timeout
    return client


def _failed_tool_message(request, error: Exception):
    """The result a failed tool gives back to the agent, in place of a crash."""
    from langchain_core.messages import ToolMessage

    call = request.tool_call
    return ToolMessage(
        content=(f"The tool {call['name']} failed: {explain_failure(error)} "
                 "Tell the user this tool is unavailable. Do not guess its result."),
        tool_call_id=call["id"],
        name=call["name"],
        status="error",
    )


def tool_error_middleware():
    """Agent middleware: a failing tool returns an error result instead of crashing the run.

    The agent then explains the problem in its answer. Only the plain explanation is passed
    on, never the raw exception text.
    """
    from langchain.agents.middleware import AgentMiddleware

    class ToolErrors(AgentMiddleware):
        def wrap_tool_call(self, request, handler):
            try:
                return handler(request)
            except Exception as error:  # noqa: BLE001 - reporting every failure is the point
                return _failed_tool_message(request, error)

        async def awrap_tool_call(self, request, handler):
            try:
                return await handler(request)
            except Exception as error:  # noqa: BLE001
                return _failed_tool_message(request, error)

    return ToolErrors()
