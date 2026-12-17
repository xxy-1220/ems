from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置，来源优先级：环境变量 > backend/.env > 根目录 .env > 默认值。"""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "校园失物招领与二手交易平台"
    version: str = "0.1.0"
    env: str = "dev"
    debug: bool = False
    api_prefix: str = "/api/v1"

    database_url: str = "mysql+pymysql://campus:campus@127.0.0.1:3306/campus_trade?charset=utf8mb4"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    jwt_secret: str = "dev-only-secret-change-me-in-production-environment"
    jwt_refresh_secret: str = "dev-only-refresh-secret-change-me-in-production-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_days: int = 7
    bcrypt_rounds: int = 12

    # 手机号确定性加密（AES-SIV）密钥，urlsafe base64 的 64 字节；生产必须替换
    phone_aes_key: str = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="

    # 登录风控（PRD FR-01-01：连续 5 次失败锁定 10 分钟、登录 5 次/分钟）
    login_max_failures: int = 5
    login_lock_minutes: int = 10
    login_rate_per_minute: int = 5
    login_rate_window_seconds: int = 60

    # 新密码规则（首次登录强制改密时校验）
    password_min_length: int = 8
    password_max_length: int = 20

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    storage_backend: str = "local"
    storage_local_dir: str = "./uploads"
    storage_public_base_url: str = "http://127.0.0.1:8000/uploads"
    upload_max_mb: int = 5

    # 单端口部署：npm run build 产物目录，存在 index.html 时由后端托管 SPA
    frontend_dist_dir: str = "../frontend/dist"

    item_expire_days_lost: int = 30
    item_expire_days_trade: int = 60
    seller_confirm_hours: int = 48
    claim_close_hours: int = 48
    bid_fallback_max_times: int = 3
    scheduler_enabled: bool = True

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()
