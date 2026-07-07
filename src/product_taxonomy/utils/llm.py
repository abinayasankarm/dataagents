from typing import Optional, Any, Dict
from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from .config import settings
from .logger import set_logger

LOGGER = set_logger("product_taxonomy.llm", "logs/llm.log")

class llm:
    """Enhanced LLM client with better error handling and optimization."""
    
    def __init__(self, model_name: str, temperature: float = 0.7, max_tokens: Optional[int] = None):
        self.api_key = settings.api_key
        self.model_name = model_name
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._model = None
        self._model_cache: Dict[str, Any] = {}

    def _intialize_model(self):
        """Initialize the LLM model with retry middleware for resilience."""
        try:
            if self._model is None:
                LOGGER.info(f"Initializing model: {self.model_name}")
                self._model = create_agent(
                    model=self.model_name,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    middleware=[
                        ModelRetryMiddleware(max_retries=3),
                    ]
                )
                LOGGER.info(f"Model {self.model_name} initialized successfully")
            return self._model
        except Exception as e:
            LOGGER.error(f"Failed to initialize model {self.model_name}: {str(e)}")
            raise e
    
    def get_model(self):
        """Get or initialize the model."""
        if self._model is None:
            return self._intialize_model()
        return self._model
    
    def invoke(self, prompt: str, **kwargs) -> str:
        """Call the LLM with the given prompt and return the response."""
        try:
            model = self.get_model()
            response = model.invoke(prompt, **kwargs)
            content = getattr(response, "content", response)
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in content
                )
            return str(content)
        except Exception as e:
            LOGGER.error(f"Error invoking model: {str(e)}")
            raise e

    




