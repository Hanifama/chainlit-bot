import os

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama-3.1-8b-instruct-indoedu:latest")

bucket_name = os.getenv("BUCKET_NAME", "kitagapai")
aws_access_key = os.getenv("APP_AWS_ACCESS_KEY", "330540222bf9e7b28ac3fa0469e5ecf2")
aws_secret_key = os.getenv("APP_AWS_SECRET_KEY", "42a62de522ca4a0338665ce5d6a95f61f77ddde9a6ffbd6ae1b1c832a2242d57")
aws_region = os.getenv("APP_AWS_REGION", "ap-southeast-1")
aws_endpoint = os.getenv("AWS_ENDPOINT", "https://psbnfafqbmxtbawaxman.supabase.co/storage/v1/s3")

tavily_api_key = os.getenv("TAVILY_API_KEY")