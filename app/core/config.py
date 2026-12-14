# here we are creating the setting instance to read the .env file when the app starts , it validates that all the variables defined in this Setting class are present in .env , if not then app crashes on start-up

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import PostgresDsn

class Settings(BaseSettings):
    #App Settings
    PROJECT_NAME:str = "Test-Series-API"
    API_V1:str = "/api/v1"

    # Database Settings
    DATABASE_URL:str

    # Security Settings
    # SECRET_KEY: str
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int
    JWT_ALGORITHM:str="HS256"
    JWT_SECRET_KEY:str

    # Object Storage (MinIO / S3)
    MINIO_ENDPOINT: str = "http://localhost:9000"
    MINIO_EXTERNAL_ENDPOINT: str = "http://localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "answer-sheets"
    MINIO_SECURE: bool = False
    MAX_PDF_SIZE_BYTES: int = 10 * 1024 * 1024

    # tell pydantic to read from the .env file in the root directory
    model_config=SettingsConfigDict(env_file=".env",env_file_encoding="utf-8",extra="ignore")

setting=Settings()

    


