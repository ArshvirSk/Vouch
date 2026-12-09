from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Runtime
    environment: str = "development"
    # Comma-separated browser origins allowed by CORS
    cors_origins: str = "http://localhost:3000"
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

    # Best-effort per-IP rate limiting (single process; use Redis for a
    # multi-instance deployment).
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 10

    # Local end-to-end escape hatch. Only honoured when environment is
    # "development"; lets tests authenticate with X-Dev-User instead of a
    # real Privy token. Never enable this in production.
    dev_auth: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://vouch:vouch_dev_password@localhost:5432/vouch"
    database_url_sync: str = "postgresql://vouch:vouch_dev_password@localhost:5432/vouch"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    secret_key: str = "vouch-dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours
    
    # Supabase (Auth)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    privy_app_id: str = ""

    # Gemini LLM for Falsifiability
    # Supported models: any Gemini model id, e.g. "gemini-2.5-flash"
    llm_model: str = "gemini-2.5-flash"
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
    # coverage 10/25/50/70%, 20 seeds, N=30. The worst-case score over worlds
    # at coverage >=25% picks threshold 0.65 / min_shared 3 (0.046); 0.60/3
    # scores 0.041 and 0.55/3 scores 0.040. 0.65 wins because the 30%-noise
    # world loses less: its 25%-coverage mean is 0.05 versus 0.04/0.03. The
    # 10% world is a cold-start floor (<=3 ballots per juror), so min_shared
    # 4-6 are identical there by arithmetic; it cannot pick the defaults.
    # Changing these without re-running the benchmark risks merging blocs.
    bridging_agreement_threshold: float = 0.65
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


@lru_cache()
def get_settings() -> Settings:
    return Settings()
