from functools import lru_cache
from pathlib import Path

from pydantic import (
    AliasChoices,
    AnyHttpUrl,
    Field,
    model_validator,
    PostgresDsn,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _resolve_repo_path(relative_path_str: str) -> Path:
    rel_path = Path(relative_path_str)
    if rel_path.is_absolute():
        return rel_path
    repo_path = PROJECT_ROOT / rel_path
    if repo_path.exists() or repo_path.parent.exists():
        return repo_path
    return rel_path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    name: str = Field(
        default="PolicyLens AI", validation_alias=AliasChoices("name", "APP_NAME")
    )
    version: str = Field(
        default="0.1.0", validation_alias=AliasChoices("version", "APP_VERSION")
    )
    environment: str = Field(
        default="development", validation_alias=AliasChoices("environment", "APP_ENVIRONMENT")
    )
    log_level: str = Field(
        default="INFO", validation_alias=AliasChoices("log_level", "APP_LOG_LEVEL")
    )
    cors_origins: list[AnyHttpUrl] = Field(
        default=["http://localhost:3000"],
        validation_alias=AliasChoices("cors_origins", "APP_CORS_ORIGINS"),
    )
    database_url: PostgresDsn = Field(
        default=PostgresDsn(
            "postgresql://policylens:policylens_secret@localhost:5432/policylens_db"
        ),
        validation_alias=AliasChoices("database_url", "DATABASE_URL"),
    )
    weaviate_url: AnyHttpUrl = Field(
        default=AnyHttpUrl("http://localhost:8080"),
        validation_alias=AliasChoices("weaviate_url", "WEAVIATE_URL"),
    )
    health_check_timeout: float = Field(default=2.0, ge=0.1, le=10.0)
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    database_pool_timeout: float = Field(default=30.0, ge=1.0, le=120.0)
    upload_directory: Path = Field(
        default_factory=lambda: _resolve_repo_path("data/uploads")
    )
    max_upload_size_bytes: int = Field(default=20 * 1024 * 1024, ge=1)
    max_pdf_pages: int = Field(default=500, ge=1)
    max_extracted_characters: int = Field(default=5_000_000, ge=1)
    max_chunks_per_document: int = Field(default=10_000, ge=1)
    chunk_target_tokens: int = Field(default=600, ge=10)
    chunk_max_tokens: int = Field(default=800, ge=10)
    chunk_overlap_tokens: int = Field(default=100, ge=0)
    chunk_min_tokens: int = Field(default=50, ge=1)
    pdf_min_text_characters: int = Field(default=50, ge=1)
    pdf_min_text_per_page: int = Field(default=10, ge=1)
    weaviate_grpc_host: str = "localhost"
    weaviate_api_key: str | None = None
    weaviate_collection_name: str = "PolicyChunk"
    weaviate_distance_metric: str = "cosine"
    embedding_provider: str = "deterministic"
    embedding_model: str = "policylens-deterministic-v1"
    embedding_api_key: str | None = None
    embedding_base_url: AnyHttpUrl = "https://api.openai.com/v1"
    embedding_dimensions: int = Field(default=256, ge=8)
    embedding_batch_size: int = Field(default=32, ge=1, le=2048)
    embedding_max_input_tokens: int = Field(default=8000, ge=32)
    embedding_request_timeout_seconds: float = Field(default=30.0, ge=1)
    embedding_max_retries: int = Field(default=3, ge=0, le=10)
    embedding_input_template_version: str = "v1"
    search_default_limit: int = Field(default=10, ge=1)
    search_max_limit: int = Field(default=50, ge=1, le=200)
    search_max_query_characters: int = Field(default=2000, ge=1)
    search_max_distance: float | None = Field(default=None, ge=0)
    enable_debug_endpoints: bool = True
    retrieval_default_strategy: str = "hybrid_reranked"
    retrieval_candidate_limit: int = Field(default=20, ge=1, le=200)
    retrieval_final_limit: int = Field(default=10, ge=1, le=100)
    retrieval_max_candidate_limit: int = Field(default=100, ge=1, le=500)
    retrieval_max_results_per_document: int = Field(default=5, ge=1, le=100)
    retrieval_max_adjacent_chunks: int = Field(default=3, ge=1, le=20)
    hybrid_alpha: float = Field(default=0.6, ge=0, le=1)
    hybrid_fusion_type: str = "relative_score"
    hybrid_candidate_limit: int = Field(default=20, ge=1, le=200)
    hybrid_default_limit: int = Field(default=10, ge=1, le=100)
    hybrid_max_limit: int = Field(default=50, ge=1, le=200)
    query_rewrite_enabled: bool = False
    query_rewrite_provider: str = "rule_based"
    query_rewrite_model: str = "gpt-4.1-mini"
    query_rewrite_api_key: str | None = None
    query_rewrite_base_url: AnyHttpUrl = "https://api.openai.com/v1"
    query_rewrite_timeout_seconds: float = Field(default=15, ge=1)
    query_rewrite_max_retries: int = Field(default=2, ge=0, le=10)
    query_rewrite_prompt_version: str = "v1"
    query_rewrite_min_query_length: int = Field(default=40, ge=1)
    query_rewrite_on_weak_results: bool = False
    reranker_enabled: bool = True
    reranker_provider: str = "deterministic"
    reranker_model: str = "policylens-lexical-v1"
    reranker_api_key: str | None = None
    reranker_base_url: AnyHttpUrl = "https://api.cohere.com/v2"
    reranker_top_n: int = Field(default=10, ge=1, le=100)
    reranker_batch_size: int = Field(default=32, ge=1, le=256)
    reranker_timeout_seconds: float = Field(default=20, ge=1)
    reranker_max_retries: int = Field(default=2, ge=0, le=10)
    reranker_strict_failure: bool = False
    evidence_min_reranker_score: float = Field(default=0.15, ge=0, le=1)
    evidence_min_result_count: int = Field(default=1, ge=1)
    evidence_min_score_gap: float = Field(default=0.02, ge=0, le=1)
    evidence_min_relevance_score: float = Field(default=0.2, ge=0, le=1)
    evidence_exact_match_bonus: float = Field(default=0.1, ge=0, le=1)
    conflict_min_topic_alignment: float = Field(default=0.35, ge=0, le=1)
    llm_provider: str = "deterministic"
    llm_model: str = "policylens-deterministic-answer-v1"
    llm_api_key: str | None = None
    llm_base_url: AnyHttpUrl = "https://api.openai.com/v1"
    llm_timeout_seconds: float = Field(default=30, ge=1)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    llm_temperature: float = Field(default=0, ge=0, le=2)
    llm_max_output_tokens: int = Field(default=1200, ge=128)
    llm_max_context_tokens: int = Field(default=16000, ge=1024)
    answer_prompt_version: str = "v1"
    answer_max_evidence_chunks: int = Field(default=5, ge=1, le=50)
    answer_max_context_tokens: int = Field(default=8000, ge=256)
    answer_reserved_output_tokens: int = Field(default=1200, ge=128)
    answer_max_chunks_per_document: int = Field(default=3, ge=1, le=20)
    answer_allow_adjacent_chunks: bool = True
    answer_allow_weak_evidence: bool = False
    answer_allow_conflicting_evidence: bool = False
    answer_call_llm_on_insufficient_evidence: bool = False
    answer_repair_enabled: bool = True
    answer_max_repair_attempts: int = Field(default=1, ge=0, le=1)
    question_decomposition_enabled: bool = True
    question_decomposition_max_parts: int = Field(default=4, ge=1, le=10)
    question_decomposition_prompt_version: str = "deterministic-v1"
    answer_completeness_validation_enabled: bool = True
    answer_completeness_strict: bool = True
    answer_completeness_max_repair_attempts: int = Field(default=1, ge=0, le=1)
    citation_require_every_claim: bool = True
    citation_reject_unknown_ids: bool = True
    citation_require_inline_markers: bool = True
    citation_max_citations_per_claim: int = Field(default=5, ge=1, le=20)
    citation_validation_strict: bool = True
    groundedness_validation_enabled: bool = True
    groundedness_provider: str = "deterministic"
    groundedness_model: str = "policylens-deterministic-groundedness-v1"
    groundedness_strict: bool = True
    groundedness_max_retries: int = Field(default=1, ge=0, le=1)
    conversation_max_history_messages: int = Field(default=12, ge=1, le=100)
    conversation_max_history_tokens: int = Field(default=2000, ge=1)
    conversation_max_user_messages: int = Field(default=6, ge=1, le=50)
    conversation_max_assistant_messages: int = Field(default=6, ge=1, le=50)
    conversation_max_question_characters: int = Field(default=2000, ge=1)
    conversation_max_title_characters: int = Field(default=120, ge=10, le=255)
    conversation_context_resolution_enabled: bool = True
    conversation_query_provider: str = "deterministic"
    conversation_query_model: str = "policylens-conversation-query-v1"
    conversation_query_api_key: str | None = None
    conversation_query_base_url: AnyHttpUrl = "https://api.openai.com/v1"
    conversation_query_timeout_seconds: float = Field(default=15, ge=1)
    conversation_query_max_retries: int = Field(default=2, ge=0, le=10)
    conversation_query_prompt_version: str = "v1"
    conversation_title_generation_enabled: bool = True
    conversation_title_provider: str = "deterministic"
    conversation_title_model: str = "policylens-title-v1"
    conversation_title_prompt_version: str = "v1"
    conversation_include_citation_summaries: bool = False
    conversation_allow_archived_reopen: bool = True
    conversation_allow_parallel_messages: bool = False
    enable_evaluation_endpoints: bool = False
    eval_dataset_version: str = "v1"
    eval_dataset_path: Path = Field(
        default_factory=lambda: _resolve_repo_path("data/evaluation/golden")
    )
    eval_thresholds_path: Path = Field(
        default_factory=lambda: _resolve_repo_path("config/evaluation_thresholds.yaml")
    )
    eval_report_directory: Path = Field(
        default_factory=lambda: _resolve_repo_path("data/evaluation/reports")
    )
    eval_cache_directory: Path = Field(
        default_factory=lambda: _resolve_repo_path("data/evaluation/cache")
    )
    eval_default_suite: str = "full"
    eval_fail_on_threshold: bool = True
    eval_baseline_run_id: str | None = None
    eval_llm_judge_enabled: bool = False
    eval_llm_judge_provider: str = "deterministic"
    eval_llm_judge_model: str = "policylens-evaluation-v1"
    eval_llm_judge_api_key: str | None = None
    eval_llm_judge_base_url: AnyHttpUrl = "https://api.openai.com/v1"
    eval_llm_judge_timeout_seconds: float = Field(default=30, ge=1)
    eval_llm_judge_max_retries: int = Field(default=2, ge=0, le=10)
    eval_ragas_enabled: bool = False
    eval_max_absolute_regression: float = Field(default=0.03, ge=0)
    eval_max_relative_regression: float = Field(default=0.05, ge=0)
    eval_latency_regression_percent: float = Field(default=25, ge=0)
    auth_provider: str = Field(
        default="development",
        validation_alias=AliasChoices("auth_provider", "AUTH_PROVIDER"),
    )
    auth_required: bool = Field(
        default=True,
        validation_alias=AliasChoices("auth_required", "AUTH_REQUIRED"),
    )
    auth_development_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("auth_development_enabled", "AUTH_DEVELOPMENT_ENABLED"),
    )
    auth_jwt_issuer: str | None = Field(
        default="http://localhost/issuer",
        validation_alias=AliasChoices("auth_jwt_issuer", "AUTH_JWT_ISSUER"),
    )
    auth_jwt_audience: str | None = Field(
        default="policylens",
        validation_alias=AliasChoices("auth_jwt_audience", "AUTH_JWT_AUDIENCE"),
    )
    auth_jwt_jwks_url: str | None = Field(
        default="http://localhost/jwks.json",
        validation_alias=AliasChoices("auth_jwt_jwks_url", "AUTH_JWT_JWKS_URL"),
    )
    auth_jwt_algorithms: str = "RS256"
    auth_clock_skew_seconds: int = Field(default=30, ge=0, le=300)
    auth_external_subject_claim: str = "sub"
    auth_email_claim: str = "email"
    auth_name_claim: str = "name"
    auth_bootstrap_owner_subject: str | None = None
    auth_bootstrap_owner_email: str | None = None
    invitation_provider: str = "development"
    invitation_base_url: AnyHttpUrl = "http://localhost:3000/invitations/accept"
    invitation_expiry_hours: int = Field(default=72, ge=1, le=720)
    invitation_token_bytes: int = Field(default=32, ge=32, le=128)
    audit_log_enabled: bool = True
    audit_log_strict: bool = False
    background_jobs_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("background_jobs_enabled", "BACKGROUND_JOBS_ENABLED"),
    )
    celery_task_always_eager: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "celery_task_always_eager", "CELERY_TASK_ALWAYS_EAGER"
        ),
    )
    celery_task_eager_propagates: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "celery_task_eager_propagates", "CELERY_TASK_EAGER_PROPAGATES"
        ),
    )
    job_broker_url: str = Field(
        default="redis://redis:6379/0",
        validation_alias=AliasChoices("job_broker_url", "JOB_BROKER_URL"),
    )
    job_result_backend_url: str = Field(
        default="redis://redis:6379/1",
        validation_alias=AliasChoices("job_result_backend_url", "JOB_RESULT_BACKEND_URL"),
    )
    document_processing_queue: str = Field(
        default="document-processing",
        validation_alias=AliasChoices("document_processing_queue", "DOCUMENT_PROCESSING_QUEUE"),
    )
    document_processing_max_retries: int = Field(
        default=3,
        ge=0,
        validation_alias=AliasChoices(
            "document_processing_max_retries", "DOCUMENT_PROCESSING_MAX_RETRIES"
        ),
    )
    document_processing_retry_base_seconds: int = Field(
        default=5,
        ge=1,
        validation_alias=AliasChoices(
            "document_processing_retry_base_seconds", "DOCUMENT_PROCESSING_RETRY_BASE_SECONDS"
        ),
    )
    document_processing_task_timeout_seconds: float = Field(
        default=900.0,
        ge=1,
        validation_alias=AliasChoices(
            "document_processing_task_timeout_seconds",
            "DOCUMENT_PROCESSING_TASK_TIMEOUT_SECONDS",
        ),
    )
    document_processing_soft_timeout_seconds: float = Field(
        default=840.0,
        ge=1,
        validation_alias=AliasChoices(
            "document_processing_soft_timeout_seconds",
            "DOCUMENT_PROCESSING_SOFT_TIMEOUT_SECONDS",
        ),
    )
    worker_concurrency: int = Field(
        default=2,
        ge=1,
        validation_alias=AliasChoices("worker_concurrency", "WORKER_CONCURRENCY"),
    )
    job_status_retention_seconds: int = Field(
        default=86400,
        ge=60,
        validation_alias=AliasChoices(
            "job_status_retention_seconds", "JOB_STATUS_RETENTION_SECONDS"
        ),
    )
    failure_injection_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("failure_injection_enabled", "FAILURE_INJECTION_ENABLED"),
    )

    @model_validator(mode="after")
    def validate_retrieval_limits(self) -> "Settings":
        if self.retrieval_candidate_limit < self.retrieval_final_limit:
            raise ValueError("RETRIEVAL_CANDIDATE_LIMIT must be >= RETRIEVAL_FINAL_LIMIT")
        if self.retrieval_candidate_limit > self.retrieval_max_candidate_limit:
            raise ValueError("RETRIEVAL_CANDIDATE_LIMIT must be <= RETRIEVAL_MAX_CANDIDATE_LIMIT")
        if self.hybrid_candidate_limit > self.hybrid_max_limit:
            raise ValueError("HYBRID_CANDIDATE_LIMIT must be <= HYBRID_MAX_LIMIT")
        usable_context = self.llm_max_context_tokens - self.answer_reserved_output_tokens
        if self.answer_max_context_tokens > usable_context:
            raise ValueError(
                "ANSWER_MAX_CONTEXT_TOKENS must leave ANSWER_RESERVED_OUTPUT_TOKENS "
                "inside LLM_MAX_CONTEXT_TOKENS"
            )
        environment = self.environment.casefold()
        if environment in {"production", "prod"} and not self.auth_required:
            raise ValueError("AUTH_REQUIRED must be enabled in a production environment")
        if self.auth_development_enabled and environment in {"production", "prod"}:
            raise ValueError(
                "AUTH_DEVELOPMENT_ENABLED cannot be enabled in a production environment"
            )
        if self.auth_provider == "development" and not self.auth_development_enabled:
            raise ValueError("AUTH_PROVIDER=development requires AUTH_DEVELOPMENT_ENABLED=true")
        if self.auth_provider not in {"development", "oidc"}:
            raise ValueError("AUTH_PROVIDER must be development or oidc")
        algorithms = self.auth_allowed_algorithms
        if not algorithms or any(item.casefold() == "none" for item in algorithms):
            raise ValueError("AUTH_JWT_ALGORITHMS must contain a signed algorithm allowlist")
        if environment in {"production", "prod"} and self.auth_jwt_jwks_url:
            if not self.auth_jwt_jwks_url.casefold().startswith("https://"):
                raise ValueError("AUTH_JWT_JWKS_URL must use HTTPS in production")
        if self.auth_provider == "oidc" and self.auth_required:
            missing = [
                name
                for name, value in (
                    ("AUTH_JWT_ISSUER", self.auth_jwt_issuer),
                    ("AUTH_JWT_AUDIENCE", self.auth_jwt_audience),
                    ("AUTH_JWT_JWKS_URL", self.auth_jwt_jwks_url),
                )
                if not value
            ]
            if missing:
                raise ValueError(f"OIDC authentication requires {', '.join(missing)}")
        return self

    @property
    def auth_allowed_algorithms(self) -> list[str]:
        return [item.strip() for item in self.auth_jwt_algorithms.split(",") if item.strip()]

    @property
    def sqlalchemy_database_url(self) -> str:
        url = str(self.database_url)
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
