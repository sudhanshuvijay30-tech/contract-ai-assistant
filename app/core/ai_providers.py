from app.schemas.contracts import AIProvider

PROVIDER_LABELS = {
    AIProvider.OLLAMA.value: "Ollama (local)",
    AIProvider.OPENAI.value: "OpenAI",
    AIProvider.ANTHROPIC.value: "Anthropic Claude",
    AIProvider.GOOGLE.value: "Google Gemini",
    AIProvider.AZURE_OPENAI.value: "Azure OpenAI",
    AIProvider.GROQ.value: "Groq",
    AIProvider.MISTRAL.value: "Mistral AI",
    AIProvider.COHERE.value: "Cohere",
    AIProvider.BEDROCK.value: "Amazon Bedrock",
    AIProvider.DEEPSEEK.value: "DeepSeek",
    AIProvider.XAI.value: "xAI Grok",
    AIProvider.OPENROUTER.value: "OpenRouter",
}

LANGCHAIN_PROVIDER_NAMES = {
    AIProvider.ANTHROPIC: "anthropic",
    AIProvider.GOOGLE: "google_genai",
    AIProvider.AZURE_OPENAI: "azure_openai",
    AIProvider.GROQ: "groq",
    AIProvider.MISTRAL: "mistralai",
    AIProvider.COHERE: "cohere",
    AIProvider.BEDROCK: "bedrock_converse",
    AIProvider.DEEPSEEK: "deepseek",
    AIProvider.XAI: "xai",
    AIProvider.OPENROUTER: "openrouter",
}

PROVIDER_KEY_NAMES = {
    AIProvider.OPENAI: "OPENAI_API_KEY",
    AIProvider.ANTHROPIC: "ANTHROPIC_API_KEY",
    AIProvider.GOOGLE: "GOOGLE_API_KEY",
    AIProvider.AZURE_OPENAI: "AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT",
    AIProvider.GROQ: "GROQ_API_KEY",
    AIProvider.MISTRAL: "MISTRAL_API_KEY",
    AIProvider.COHERE: "COHERE_API_KEY",
    AIProvider.BEDROCK: "AWS credentials and AWS_DEFAULT_REGION",
    AIProvider.DEEPSEEK: "DEEPSEEK_API_KEY",
    AIProvider.XAI: "XAI_API_KEY",
    AIProvider.OPENROUTER: "OPENROUTER_API_KEY",
}
