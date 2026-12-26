"""Application settings, loaded from environment variables and the .env file.

Run `uv run python -m algoninja.config` to check which credentials are set.
"""

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# LangSmith reads its settings straight from environment variables,
# so the .env file has to be loaded into the environment as well.
load_dotenv()


class Settings(BaseSettings):
    """Every setting has a default so tests and replay mode run without any credentials."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    alpaca_api_key: SecretStr = SecretStr("")
    alpaca_secret_key: SecretStr = SecretStr("")
    alpaca_paper: bool = True

    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = ""
    research_model: str = ""

    tavily_api_key: SecretStr = SecretStr("")

    # Set PUBLIC_DEMO=true on a public server: replay only. Live scans, paper orders and
    # every feature that spends the owner's OpenAI or Tavily quota are refused.
    public_demo: bool = False


settings = Settings()

# The stocks and ETFs the desk is allowed to research and trade.
WATCHLIST = ["SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "XLF"]


def is_set(secret: SecretStr) -> str:
    """Describe a credential without revealing it."""
    return "set" if secret.get_secret_value() else "MISSING"


def main() -> None:
    print(f"Alpaca API key:    {is_set(settings.alpaca_api_key)}")
    print(f"Alpaca secret key: {is_set(settings.alpaca_secret_key)}")
    print(f"OpenAI API key:    {is_set(settings.openai_api_key)}")
    print(f"Tavily API key:    {is_set(settings.tavily_api_key)}")
    print(f"Paper trading:     {'enabled' if settings.alpaca_paper else 'DISABLED'}")
    print(f"Public demo:       {'ON (replay only)' if settings.public_demo else 'off'}")


if __name__ == "__main__":
    main()
