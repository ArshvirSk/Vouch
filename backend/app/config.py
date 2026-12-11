import os

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Runtime
    environment: str = "development"
    # Comma-separated browser origins allowed by CORS
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Outbound notification delivery (optional). Resend sends email; a
    # webhook can forward to an automation/WhatsApp provider.
    resend_api_key: str | None = None
    notification_from_email: str = "Vouch <onboarding@resend.dev>"
    notification_webhook_url: str | None = None
    public_app_url: str = "http://localhost:3000"

    # WhatsApp Business delivery. Off unless provider and credentials are set.
    # provider: disabled | twilio | meta
    whatsapp_provider: str = "disabled"
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_whatsapp_from: str | None = None
    whatsapp_access_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_api_version: str = "v20.0"

    # Per-IP rate limiting. Counters live in memory by default; set
    # VOUCH_RATE_LIMIT_USE_REDIS=true so every API process shares the same
    # counters through the Redis instance at redis_url.
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 10
    rate_limit_use_redis: bool = False
    # Number of reverse proxies in front of the API that append to
    # X-Forwarded-For. 0 trusts the socket address only.
    trusted_proxy_count: int = 0

    # Error reporting. Sentry is used only when VOUCH_SENTRY_DSN is set.
    # Install sentry-sdk to enable it.
    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.0

    # Local end-to-end escape hatch. Defaults to false and needs an explicit
    # VOUCH_DEV_AUTH=true env flag; it is only honoured when the runtime
    # environment is "development". Startup fails if it is set while
    # VOUCH_ENV=production.
    dev_auth: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://vouch:vouch_dev_password@localhost:5432/vouch"
    database_url_sync: str = "postgresql://vouch:vouch_dev_password@localhost:5432/vouch"
    # Pool tuning for hosted Postgres (for example Supabase). A pooled
    # connection that the server closed while idle fails the next request
    # without pre-ping.
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle_seconds: int = 1800
    db_pool_pre_ping: bool = True

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    secret_key: str = "vouch-dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours
    # Optional key for phone-number encryption. When empty, a key is derived
    # from secret_key. Changing either value makes old numbers unreadable.
    phone_encryption_key: str = ""
    
    # Supabase (Auth)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    privy_app_id: str = ""

    # Gemini LLM for Falsifiability
    # Supported models: any Gemini model id. gemini-2.5-flash is closed to
    # new API accounts, so the default is its current successor.
    llm_model: str = "gemini-3.5-flash"
    gemini_api_key: str | None = None
    enable_llm_check: bool = False

    # Vote window
    vote_window_hours: int = 72

    # Phase 4: public-figure accountability
    # Comma-separated handles promoted to moderators (bootstrap for the first ones)
    moderator_handles: str = ""
    # Jury pool size auto-assigned to commitments published from approved extractions
    public_jury_pool_size: int = 5
    # How many recent public commitments to include in a contradiction check
    contradiction_ledger_size: int = 100

    # Bridging defaults from backend/scripts/bridging_bench.py: 7 worlds x
    # coverage 10/25/50/70%, 40 seeds, N=30. Selection rule: mean ARI over
    # every world except the held-out noise30 world, at 50% coverage. The
    # leader is 0.60/5 (0.769); 0.60/2 is 0.769, 0.60/3 is 0.767 and the
    # margin is 0.001-0.002 against a paired seed std of 0.064, so the top
    # of the table is a statistical tie. We take 0.60/3 because at 25%
    # coverage (<=8 ballots per juror) min_shared 4-6 leave 57-94% of jurors
    # unclustered and drop the mean ARI to 0.01-0.15, while min_shared 3
    # keeps 0.31. noise30 at 50% scores 0.133 (0.60/2: 0.144, 0.65/3:
    # 0.110). The 10% world is a cold-start floor: <=3 ballots per juror, so
    # min_shared 4-6 are identical there by arithmetic.
    # Changing these without re-running the benchmark risks merging blocs.
    bridging_agreement_threshold: float = 0.60
    bridging_min_shared_ballots: int = 3
    # A cluster supports a verdict only when it has at least three members and
    # its mean within-cluster pairwise agreement clears this floor. Chosen
    # from the 40-seed benchmark at 50% coverage (scripts/
    # bridging_bench_results.txt): 0.70 keeps every clean world at full
    # support except 3-member blocs (size3 0.82 of 0.95) and cuts noise30
    # support from 0.40 to 0.10 of datasets. 0.80 starts rejecting the clean
    # baseline (0.93) and size3 (0.68); 0.85 drops the baseline to 0.60.
    # Swing-only support falls from 0.10 to 0.03 of datasets at 50% coverage
    # for every floor from 0.60 to 0.80, so the size rule does most of that
    # work.
    bridging_min_cluster_size: int = 3
    bridging_cluster_cohesion_floor: float = 0.70

    # Anti-sybil guards. Eligibility keeps fresh or low-reputation accounts out
    # of cross-cluster verification. Disagreement evidence is only counted on
    # promises with enough voters and must be spread across weeks so a bloc
    # cannot manufacture separation on cheap ballots.
    bridging_min_account_age_days: int = 14
    bridging_min_reputation: float = 10.0
    bridging_min_resolved_votes: int = 5
    bridging_low_signal_min_voters: int = 5
    bridging_min_disagreements: int = 3
    bridging_disagreement_min_weeks: int = 2
    bridging_flag_window_days: int = 7
    bridging_flag_same_window_ratio: float = 0.60

    # Reputation
    reputation_recompute_interval_minutes: int = 15
    reputation_decay_factor: float = 0.95  # per-event decay for older events

    class Config:
        env_file = ".env"
        env_prefix = "VOUCH_"


TRUE_VALUES = {"1", "true", "yes", "on"}
PRODUCTION_VALUES = {"production", "prod"}


def dev_auth_enabled(settings: Settings) -> bool:
    """Dev auth needs the setting AND an explicit VOUCH_DEV_AUTH env flag.

    The setting alone is not enough, so a stray config file cannot open the
    X-Dev-User escape hatch.
    """
    if not settings.dev_auth:
        return False
    return os.environ.get("VOUCH_DEV_AUTH", "").strip().lower() in TRUE_VALUES


def runtime_environment(settings: Settings) -> str:
    """VOUCH_ENV wins over the configured environment when both are set."""
    return (os.environ.get("VOUCH_ENV") or settings.environment or "").strip().lower()


def ensure_safe_runtime(settings: Settings) -> None:
    """Refuse to start with dev auth turned on in production."""
    if settings.dev_auth and runtime_environment(settings) in PRODUCTION_VALUES:
        raise RuntimeError(
            "VOUCH_DEV_AUTH must not be set when VOUCH_ENV=production"
        )


@lru_cache()
def get_settings() -> Settings:
    return Settings()
