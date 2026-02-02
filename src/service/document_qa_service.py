import os
import uuid
import asyncio

import boto3
from botocore.client import Config

from src.repository.weaviate_repository import WeaviateRepository
from src.utils.loader import DocumentProcessor
from src.service.ollama_service import OllamaService

doc_processor = DocumentProcessor()

class DocumentQAService:
    def __init__(self):
        """
        Initialize the DocumentQAService.
        Load environment variables, initialize storage configuration,
        repository, and LLM service.
        """
        # Load S3 configuration from environment variables
        self.s3_bucket = os.getenv("BUCKET_NAME")
        self.s3_access_key = os.getenv("APP_AWS_ACCESS_KEY")
        self.s3_secret_key = os.getenv("APP_AWS_SECRET_KEY")
        self.s3_region = os.getenv("APP_AWS_REGION")
        self.s3_endpoint = os.getenv("DEV_AWS_ENDPOINT")

        # Load Ollama configuration from environment variables
        self.ollama_model = os.getenv("OLLAMA_MODEL")
        self.ollama_host = os.getenv("OLLAMA_HOST")

        # Initialize the Weaviate repository and LLM services
        self.weaviate_repo = WeaviateRepository()
        self.ollama_service = OllamaService(
            model=self.ollama_model,
            ollama_host=self.ollama_host
        )
        self.llm = OllamaService(
            model=self.ollama_model,
            ollama_host=self.ollama_host
        )

    def upload_file_to_storage(self, file_path: str, file_name: str):
        """
        Upload a file to the configured S3-compatible storage.
        Returns the public URL of the uploaded file.
        """
        try:
            # print("[DEBUG] Starting file upload via boto3...")

            file_extension = file_name.split('.')[-1]
            file_id = f"{uuid.uuid4()}.{file_extension}"
            s3_key = f"{file_id}"

            s3 = boto3.client(
                's3',
                endpoint_url=self.s3_endpoint,
                aws_access_key_id=self.s3_access_key,
                aws_secret_access_key=self.s3_secret_key,
                region_name=self.s3_region,
                config=Config(signature_version='s3v4')
            )

            s3.upload_file(
                Filename=file_path,
                Bucket=self.s3_bucket,
                Key=s3_key,
                ExtraArgs={"ACL": "public-read"}
            )

            public_url = f"{self.s3_endpoint}/{self.s3_bucket}/{s3_key}"
            # print(f"[DEBUG] Upload successful! File URL: {public_url}")
            return public_url

        except Exception as e:
            # print(f"[EXCEPTION] Upload failed: {e}")
            raise

    def upload_and_index_document(self, file_path: str, file_name: str):
        """
        Upload a document to storage, process its content into text chunks,
        generate embeddings, and store them in the vector database.
        """
        file_url = self.upload_file_to_storage(file_path, file_name)

        # Extract text chunks from the document
        text_chunks = doc_processor.extract_text_chunks(file_path)

        # Generate vector embeddings for each text chunk
        vector_chunks = doc_processor.embed_text(text_chunks)

        doc_id = str(uuid.uuid4())

        # Upsert document chunks and embeddings to the vector store
        for chunk, vector in zip(text_chunks, vector_chunks):
            doc_data = {
                "file_name": file_name,
                "doc_id": doc_id,
                "page": chunk.metadata.get("page", 0),
                "content": chunk.page_content,
                "embedding": vector,
            }
            self.weaviate_repo.upsert_document_qa(doc_data, vector)

        return {
            "status": True,
            "message": "Document successfully uploaded and indexed into the vector store.",
            "file_url": file_url,
            "doc_id": doc_id
        }

    def ask_llm(self, question: str, context_chunks: list[str]) -> str:
        """
        Send a synchronous query to the LLM using provided context chunks.
        """
        loop = asyncio.get_event_loop()
        return loop.run_until_complete(
            self.llm.answer_from_document(question=question, context=context_chunks)
        )

    async def ask_question(self, question: str, doc_id: str):
        """
        Asynchronously query the LLM with a question and retrieve streaming responses.
        Fetch similar document chunks from the vector store and stream LLM-generated answers.
        """
        # print(f"[DEBUG] Entering ask_question()")
        # print(f"[DEBUG] Question: {question}")

        similar_docs = self.weaviate_repo.search_similar_documents(question, top_k=3, doc_id=doc_id)

        # print(f"[DEBUG] Number of similar documents found: {len(similar_docs)}")

        if not similar_docs:
            yield "No relevant documents found to answer the question."
            return

        context_chunks = [doc["content"] for doc in similar_docs]

        # print(f"[DEBUG] Sending context to LLM. Number of chunks: {len(context_chunks)}")
        # print(f"[DEBUG] Context preview: {context_chunks[0][:300]}")

        async for token in self.ollama_service.stream_answer_from_document(question, context_chunks):
            yield token
