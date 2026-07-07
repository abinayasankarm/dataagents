from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    api_key: SecretStr = Field(..., alias="API_KEY")

settings = Settings()
