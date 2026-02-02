import os

weaviate_host = os.getenv("WEAVIATE_HOST", "192.168.10.201")
weaviate_http_port = os.getenv("WEAVIATE_HTTP_PORT", "8080")
weaviate_grpc_port = os.getenv("WEAVIATE_GRPC_PORT", "50051")
weaviate_http_secure = os.getenv("WEAVIATE_HTTP_SECURE", False)
weaviate_grpc_secure = os.getenv("WEAVIATE_GRPC_SECURE", False)
weaviate_api_key = os.getenv("WEAVIATE_API_KEY")
weaviate_collection_feedback_loop = "FeedbackLoop"
weaviate_collection_document_qa = "DocumentQA"