from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    features: str = ""
    feature_backup_root: str | None = Field(default=None, max_length=1024)

    @field_validator("features")
    @classmethod
    def validate_features(cls, value):
        from ada.feature_catalog import manifest

        manifest(value)
        return value.strip()

    @property
    def feature_names(self):
        from ada.feature_catalog import manifest

        return manifest(self.features)

    model_config = SettingsConfigDict(
        env_prefix="ADA_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    database_url: str = "postgresql+psycopg://ada:ada@127.0.0.1:5432/ada"
    provider: Literal["ollama", "asu", "fake"] = "ollama"
    asu_api_key: SecretStr | None = Field(
        default=None, validation_alias="AI_MODEL_API_KEY", repr=False, exclude=True
    )
    asu_model: Literal["qwen4-35b-a3b", "qwen38-27b"] = "qwen4-35b-a3b"
    asu_tool_model: Literal["qwen4-35b-a3b", "qwen38-27b"] = "qwen38-27b"
    asu_vision_model: Literal["mistral-5-nano", "qwen38-27b"] = "mistral-5-nano"
    asu_reasoning_effort: Literal["none", "low", "medium", "high"] = "high"
    asu_max_tokens: int = Field(default=8192, ge=512, le=32768)
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.8:27b"
    ollama_keep_alive: Literal["0", "1m", "5m", "10m", "15m", "30m"] = "5m"
    ollama_release_on_shutdown: bool = False
    context_tokens: int = Field(default=8192, ge=2048, le=32768)
    output_tokens: int = Field(default=512, ge=64, le=4096)
    timeout_seconds: int = Field(default=180, ge=1, le=900)
    max_parallel: int = Field(default=1, ge=1, le=4)
    prompt_bytes: int = Field(default=6000, ge=1200, le=24000)
    memory_bytes: int = Field(default=2200, ge=0, le=12000)
    retrieval_limit: int = Field(default=8, ge=1, le=16)
    consolidation_worker_enabled: bool = True
    journal_root: str | None = Field(default=None, repr=False)
    observations_enabled: bool = False
    automatic_observations: bool = False
    bedtime_enabled: bool = False
    connected_enabled: bool = False
    workspace_root: str | None = Field(default=None, repr=False)
    calendar_creation_enabled: bool = False
    outreach_enabled: bool = False
    outreach_notifications: bool = False
    station_enabled: bool = False
    station_measure: bool = False
    calendar_changes_enabled: bool = False
    gmail_enabled: bool = False
    station_projects: bool = False
    station_github: bool = False
    calendar_deletion_enabled: bool = False
    outreach_context: bool = False
    outreach_focus: bool = False
    speaker_check: bool = False
    energy_checkins: bool = False
    voice_mood: bool = False
    future_clips: bool = False
    study_enabled: bool = False
    debug_selection: bool = False
    debate: bool = False
    one_shot: bool = False
    life_enabled: bool = False
    hands_free_enabled: bool = False
    laptop_playback_enabled: bool = False
    # The folder with Breeze, which lets the owner's phone use the laptop's voice. None turns it off.
    breeze_folder: str | None = Field(default=None, max_length=1024)
    speech_pack: str | None = Field(default=None, repr=False)
    laptop_speech_enabled: bool = False
    speech_ingress_key: str | None = Field(default=None, repr=False, pattern="^[0-9a-f]{64}$")
    speech_python: str | None = Field(default=None, repr=False)
    speech_models: str | None = Field(default=None, repr=False)
    private_history_enabled: bool = False
    conversation_controls_enabled: bool = False
    adaptive_tone: bool = False
    conversation_deletion_enabled: bool = False
    conversation_ledger_directory: str | None = Field(default=None, repr=False)
    coaching_enabled: bool = False
    scheduler_enabled: bool = False
    reflection_enabled: bool = False
    reflection_summary_enabled: bool = False
    reflection_model_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    device_enrollment_enabled: bool = False
    browser_origin: str | None = None
    session_access_seconds: int = Field(default=900, ge=60, le=3600)
    session_absolute_seconds: int = Field(default=2592000, ge=3600, le=7776000)
    session_idle_seconds: int = Field(default=604800, ge=600, le=2592000)
    deletion_worker_enabled: bool = False
    web_research_enabled: bool = False
    edge_draft_sync_enabled: bool = False
    pdf_ingestion_enabled: bool = False
    pdf_parser_manifest: str | None = None
    web_broker_manifest: str | None = None
    web_operator_contact: str | None = None
    private_read_limit_per_minute: int = Field(default=2400, ge=1, le=10000)
    private_write_limit_per_minute: int = Field(default=600, ge=1, le=5000)
    private_max_body_bytes: int = Field(default=524288, ge=262144, le=1048576)
    learning_threshold: int = Field(default=3, ge=3, le=10)
    embedding_enabled: bool = False
    embedding_model: Literal["embeddinggemma:300m"] = "embeddinggemma:300m"
    embedding_digest: str = Field(
        default="85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1",
        pattern=r"^[a-f0-9]{64}$",
    )
    embedding_dimensions: Literal[128, 256, 512, 768] = 768
    embedding_timeout_seconds: int = Field(default=10, ge=1, le=30)
    embedding_min_similarity: float = Field(default=0.7, ge=0, le=1, allow_inf_nan=False)

    @property
    def chat_context_tokens(self) -> int:
        return 262144 if self.provider == "asu" else self.context_tokens

    @property
    def chat_output_tokens(self) -> int:
        return self.asu_max_tokens if self.provider == "asu" else self.output_tokens

    @property
    def structured_context_tokens(self) -> int:
        # Existing structured schemas and output caps assume at least this window.
        return max(8192, self.context_tokens)

    @model_validator(mode="after")
    def fits_context(self):
        if self.provider == "asu":
            key = self.asu_api_key.get_secret_value() if self.asu_api_key else ""
            if (
                not key
                or len(key) > 4096
                or not key.isascii()
                or not key.isprintable()
                or " " in key
            ):
                raise ValueError("ASU requires AI_MODEL_API_KEY on the ADA server")
        if self.web_operator_contact is not None:
            from ada.web_policy import user_agent

            user_agent(self.web_operator_contact)
        if self.browser_origin is not None:
            from urllib.parse import urlsplit

            origin = urlsplit(self.browser_origin)
            if (
                origin.scheme != "https"
                or not origin.netloc
                or origin.username
                or origin.password
                or origin.path
                or origin.query
                or origin.fragment
                or self.browser_origin != f"https://{origin.netloc}"
            ):
                raise ValueError("browser_origin must be an exact HTTPS origin without a path")
        if self.prompt_bytes + self.chat_output_tokens + 512 > self.chat_context_tokens:
            raise ValueError("prompt_bytes + output_tokens + 512 must fit context_tokens")
        return self
