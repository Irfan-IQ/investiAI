"""Runtime configuration. Secrets come from the environment only."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.schemas.research import CompanyInfo

# Publishers we will accept as a corroborating source. Being on this list makes a
# source citable, not true: claim support is checked separately.
TRUSTED_NEWS_DOMAINS: frozenset[str] = frozenset(
    {
        "nseindia.com",
        "bseindia.com",
        "sebi.gov.in",
        "rbi.org.in",
        "reuters.com",
        "bloomberg.com",
        "economictimes.indiatimes.com",
        "livemint.com",
        "business-standard.com",
        "thehindubusinessline.com",
        "moneycontrol.com",
        "financialexpress.com",
        "cnbctv18.com",
        "ndtvprofit.com",
        "marketwatch.com",
        "tcs.com",
        "infosys.com",
        "hdfcbank.com",
        "hdfc.bank.in",
        "relianceindustries.com",
        "ril.com",
        "sunpharma.com",
    }
)

COMPANY_UNIVERSE: tuple[CompanyInfo, ...] = (
    CompanyInfo(
        ticker="TCS.NS",
        name="Tata Consultancy Services",
        sector="Information Technology",
        news_query='"Tata Consultancy Services" OR TCS stock NSE',
        official_domain="tcs.com",
    ),
    CompanyInfo(
        ticker="INFY.NS",
        name="Infosys",
        sector="Information Technology",
        news_query='"Infosys" stock NSE',
        official_domain="infosys.com",
    ),
    CompanyInfo(
        ticker="RELIANCE.NS",
        name="Reliance Industries",
        sector="Energy",
        news_query='"Reliance Industries" stock NSE',
        official_domain="relianceindustries.com",
    ),
    CompanyInfo(
        ticker="HDFCBANK.NS",
        name="HDFC Bank",
        sector="Financials",
        news_query='"HDFC Bank" stock NSE',
        official_domain="hdfcbank.com",
    ),
    CompanyInfo(
        ticker="SUNPHARMA.NS",
        name="Sun Pharmaceutical Industries",
        sector="Healthcare",
        news_query='"Sun Pharmaceutical" stock NSE',
        official_domain="sunpharma.com",
    ),
    CompanyInfo(
        ticker="WIPRO.NS",
        name="Wipro",
        sector="Information Technology",
        news_query='"Wipro" stock NSE',
        official_domain="wipro.com",
    ),
    CompanyInfo(
        ticker="HCLTECH.NS",
        name="HCL Technologies",
        sector="Information Technology",
        news_query='"HCL Technologies" OR HCLTech stock NSE',
        official_domain="hcltech.com",
    ),
    CompanyInfo(
        ticker="TECHM.NS",
        name="Tech Mahindra",
        sector="Information Technology",
        news_query='"Tech Mahindra" stock NSE',
        official_domain="techmahindra.com",
    ),
    CompanyInfo(
        ticker="ICICIBANK.NS",
        name="ICICI Bank",
        sector="Financials",
        news_query='"ICICI Bank" stock NSE',
        official_domain="icicibank.com",
    ),
    CompanyInfo(
        ticker="SBIN.NS",
        name="State Bank of India",
        sector="Financials",
        news_query='"State Bank of India" OR SBI stock NSE',
        official_domain="sbi.co.in",
    ),
    CompanyInfo(
        ticker="KOTAKBANK.NS",
        name="Kotak Mahindra Bank",
        sector="Financials",
        news_query='"Kotak Mahindra Bank" stock NSE',
        official_domain="kotak.com",
    ),
    CompanyInfo(
        ticker="AXISBANK.NS",
        name="Axis Bank",
        sector="Financials",
        news_query='"Axis Bank" stock NSE',
        official_domain="axisbank.com",
    ),
    CompanyInfo(
        ticker="BAJFINANCE.NS",
        name="Bajaj Finance",
        sector="Financials",
        news_query='"Bajaj Finance" stock NSE',
        official_domain="bajajfinserv.in",
    ),
    CompanyInfo(
        ticker="BHARTIARTL.NS",
        name="Bharti Airtel",
        sector="Telecom",
        news_query='"Bharti Airtel" stock NSE',
        official_domain="airtel.in",
    ),
    CompanyInfo(
        ticker="ITC.NS",
        name="ITC Limited",
        sector="Consumer Staples",
        news_query='"ITC" stock NSE',
        official_domain="itcportal.com",
    ),
    CompanyInfo(
        ticker="HINDUNILVR.NS",
        name="Hindustan Unilever",
        sector="Consumer Staples",
        news_query='"Hindustan Unilever" OR HUL stock NSE',
        official_domain="hul.co.in",
    ),
    CompanyInfo(
        ticker="NESTLEIND.NS",
        name="Nestle India",
        sector="Consumer Staples",
        news_query='"Nestle India" stock NSE',
        official_domain="nestle.in",
    ),
    CompanyInfo(
        ticker="TATAMOTORS.NS",
        name="Tata Motors",
        sector="Automobiles",
        news_query='"Tata Motors" stock NSE',
        official_domain="tatamotors.com",
    ),
    CompanyInfo(
        ticker="MARUTI.NS",
        name="Maruti Suzuki India",
        sector="Automobiles",
        news_query='"Maruti Suzuki" stock NSE',
        official_domain="marutisuzuki.com",
    ),
    CompanyInfo(
        ticker="M&M.NS",
        name="Mahindra & Mahindra",
        sector="Automobiles",
        news_query='"Mahindra & Mahindra" stock NSE',
        official_domain="mahindra.com",
    ),
    CompanyInfo(
        ticker="BAJAJ-AUTO.NS",
        name="Bajaj Auto",
        sector="Automobiles",
        news_query='"Bajaj Auto" stock NSE',
        official_domain="bajajauto.com",
    ),
    CompanyInfo(
        ticker="LT.NS",
        name="Larsen & Toubro",
        sector="Industrials",
        news_query='"Larsen & Toubro" OR L&T stock NSE',
        official_domain="larsentoubro.com",
    ),
    CompanyInfo(
        ticker="HAL.NS",
        name="Hindustan Aeronautics",
        sector="Industrials",
        news_query='"Hindustan Aeronautics" OR HAL stock NSE',
        official_domain="hal-india.co.in",
    ),
    CompanyInfo(
        ticker="BEL.NS",
        name="Bharat Electronics",
        sector="Industrials",
        news_query='"Bharat Electronics" OR BEL stock NSE',
        official_domain="bel-india.in",
    ),
    CompanyInfo(
        ticker="TITAN.NS",
        name="Titan Company",
        sector="Consumer Discretionary",
        news_query='"Titan Company" stock NSE',
        official_domain="titancompany.in",
    ),
    CompanyInfo(
        ticker="TRENT.NS",
        name="Trent",
        sector="Consumer Discretionary",
        news_query='"Trent" Tata stock NSE',
        official_domain="trentlimited.com",
    ),
    CompanyInfo(
        ticker="ASIANPAINT.NS",
        name="Asian Paints",
        sector="Materials",
        news_query='"Asian Paints" stock NSE',
        official_domain="asianpaints.com",
    ),
    CompanyInfo(
        ticker="ULTRACEMCO.NS",
        name="UltraTech Cement",
        sector="Materials",
        news_query='"UltraTech Cement" stock NSE',
        official_domain="ultratechcement.com",
    ),
    CompanyInfo(
        ticker="TATASTEEL.NS",
        name="Tata Steel",
        sector="Metals",
        news_query='"Tata Steel" stock NSE',
        official_domain="tatasteel.com",
    ),
    CompanyInfo(
        ticker="JSWSTEEL.NS",
        name="JSW Steel",
        sector="Metals",
        news_query='"JSW Steel" stock NSE',
        official_domain="jsw.in",
    ),
    CompanyInfo(
        ticker="HINDALCO.NS",
        name="Hindalco Industries",
        sector="Metals",
        news_query='"Hindalco" stock NSE',
        official_domain="hindalco.com",
    ),
    CompanyInfo(
        ticker="DRREDDY.NS",
        name="Dr. Reddy's Laboratories",
        sector="Healthcare",
        news_query='"Dr Reddy" stock NSE',
        official_domain="drreddys.com",
    ),
    CompanyInfo(
        ticker="CIPLA.NS",
        name="Cipla",
        sector="Healthcare",
        news_query='"Cipla" stock NSE',
        official_domain="cipla.com",
    ),
    CompanyInfo(
        ticker="NTPC.NS",
        name="NTPC",
        sector="Utilities",
        news_query='"NTPC" stock NSE',
        official_domain="ntpc.co.in",
    ),
    CompanyInfo(
        ticker="POWERGRID.NS",
        name="Power Grid Corporation",
        sector="Utilities",
        news_query='"Power Grid" stock NSE',
        official_domain="powergrid.in",
    ),
    CompanyInfo(
        ticker="ONGC.NS",
        name="Oil & Natural Gas Corporation",
        sector="Energy",
        news_query='"ONGC" stock NSE',
        official_domain="ongcindia.com",
    ),
    CompanyInfo(
        ticker="COALINDIA.NS",
        name="Coal India",
        sector="Energy",
        news_query='"Coal India" stock NSE',
        official_domain="coalindia.in",
    ),
    CompanyInfo(
        ticker="ADANIPORTS.NS",
        name="Adani Ports & SEZ",
        sector="Infrastructure",
        news_query='"Adani Ports" stock NSE',
        official_domain="adaniports.com",
    ),
    CompanyInfo(
        ticker="ADANIENT.NS",
        name="Adani Enterprises",
        sector="Industrials",
        news_query='"Adani Enterprises" stock NSE',
        official_domain="adanienterprises.com",
    ),
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(Path(__file__).resolve().parents[1] / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mongodb_uri: SecretStr | None = None
    mongodb_database: str = "investiai"
    app_environment: str = "development"

    app_name: str = "PromptWaves Research Desk"
    benchmark_ticker: str = "^NSEI"
    benchmark_name: str = "NIFTY 50"
    forecast_horizon_trading_days: int = 20
    forecast_lookback_trading_days: int = 750

    # LLM provider. Absent key => explicitly labelled fixture mode.
    llm_provider: str = "anthropic"
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: SecretStr | None = None
    gemini_api_key_2: SecretStr | None = None
    gemini_api_key_3: SecretStr | None = None
    gemini_api_keys: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 60.0
    llm_max_output_tokens: int = 2000

    # Ingestion limits. Bounded input sizes are a security control.
    news_max_items: int = 12
    news_timeout_seconds: float = 20.0
    max_passage_chars: int = 1200
    max_feed_item_chars: int = 8000
    http_max_response_bytes: int = 2_000_000
    filing_discovery_enabled: bool = True
    filing_discovery_max_documents: int = Field(default=2, ge=1, le=5)

    # Per-process safeguards. Use one worker unless a shared gateway enforces global quotas.
    api_rate_limit_per_minute: int = Field(default=600, ge=1)
    max_concurrent_research: int = Field(default=2, ge=1)
    llm_max_requests_per_run: int = Field(default=7, ge=1)
    llm_max_requests_per_hour: int = Field(default=100, ge=1)

    virtual_capital: float = 100_000.0

    # The Vite dev server moves port when 5173 is busy, so allow any localhost port.
    # Credentials are not allowed on CORS requests, so this only exposes local reads.
    cors_origin_regex: str = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://[a-z0-9-]+\.onrender\.com$"
    cors_origins: list[str] = [
        "https://investiai-vguu.onrender.com",
        "https://investi-ai-tau.vercel.app",
    ]

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key)
        if self.llm_provider == "gemini":
            return bool(self.gemini_keys())
        return False

    def gemini_keys(self) -> list[str]:
        """Return configured Gemini API keys in priority order without duplicates."""
        candidates: list[str] = []
        for secret in (self.gemini_api_key, self.gemini_api_key_2, self.gemini_api_key_3):
            if secret:
                value = secret.get_secret_value().strip()
                if value:
                    candidates.append(value)
        if self.gemini_api_keys:
            for part in self.gemini_api_keys.get_secret_value().split(","):
                value = part.strip()
                if value:
                    candidates.append(value)
        return list(dict.fromkeys(candidates))

    @property
    def companies(self) -> tuple[CompanyInfo, ...]:
        return COMPANY_UNIVERSE

    def company(self, ticker: str) -> CompanyInfo | None:
        upper = ticker.upper()
        return next((c for c in COMPANY_UNIVERSE if c.ticker.upper() == upper), None)


@lru_cache
def get_settings() -> Settings:
    return Settings()
