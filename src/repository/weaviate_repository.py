import time
import weaviate

from loguru import logger

from weaviate import WeaviateClient
from weaviate.auth import AuthApiKey
from weaviate.collections.classes.config import DataType, Property
from weaviate.classes.init import AdditionalConfig, Timeout
from weaviate.exceptions import WeaviateConnectionError
from weaviate.classes.query import MetadataQuery
from weaviate.classes.query import Filter

from scipy.spatial.distance import cosine

from src.advice.error import VectorDBError
from src.model.feedback_loop import FeedbackLoop
from src.utils.config import config
from src.utils.loader import DocumentProcessor

class WeaviateRepository:
    def __init__(self):
        self._client: WeaviateClient = None
        self._connect_retries = 3
        self._connect_retry_delay = 5
        self._connect()
        self.doc_processor = DocumentProcessor()
        
    @property
    def client(self) -> WeaviateClient:
        """Get Weaviate client with connection check"""
        if self._client is None:
            self._connect()
        elif not self._client.is_ready():
            logger.warning("Weaviate connection lost, reconnecting...")
            self._connect()
        return self._client
    
    def _initialize_client(self):
        """Initialize Weaviate client with connection parameters"""
        return weaviate.connect_to_custom(
            http_host=config.weaviate_host,
            http_port=config.weaviate_http_port,
            http_secure=config.weaviate_http_secure,
            grpc_host=config.weaviate_host,
            grpc_port=config.weaviate_grpc_port,
            grpc_secure=config.weaviate_grpc_secure,
            auth_credentials=None if config.weaviate_api_key is None else AuthApiKey(config.weaviate_api_key),
            additional_config=AdditionalConfig(
                timeout=Timeout(
                    init=30,
                    query=60,
                    insert=120,
                )
            )
        )
        
    def _connect(self):
        """Establish connection to Weaviate with retries"""
        for attempt in range(self._connect_retries):
            try:
                logger.info(f"Attempting to connect to Weaviate (attempt {attempt + 1}/{self._connect_retries})")

                self._client = self._initialize_client()

                if not self._client.is_ready():
                    raise WeaviateConnectionError("Weaviate not ready after connection")

                logger.info("Successfully connected to Weaviate")

                self._ensure_collection_feedback_loop_exists()
                self._ensure_collection_document_qa_exists()
                return

            except Exception as e:
                logger.error(f"Connection attempt {attempt + 1} failed: {str(e)}")
                if attempt < self._connect_retries - 1:
                    logger.info(f"Retrying in {self._connect_retry_delay} seconds...")
                    time.sleep(self._connect_retry_delay)
                else:
                    logger.error("All connection attempts failed")
                    raise VectorDBError(f"Failed to connect to Weaviate: {str(e)}")
                
    def _ensure_collection_feedback_loop_exists(self):
        """Ensure the 'FeedbackLoop' collection exists in Weaviate"""
        
        if config.weaviate_collection_feedback_loop in self.client.collections.list_all().keys():
            logger.info(f"Collection {config.weaviate_collection_feedback_loop} already exists")
            return
        
        logger.info(f"Creating {config.weaviate_collection_feedback_loop} collection in Weaviate")
    
        self.client.collections.create(
            name=config.weaviate_collection_feedback_loop,
            properties=[
                Property(
                    name="user_id",
                    data_type=DataType.TEXT,
                    description="ID of the user providing feedback",
                    index_filterable=True,
                    index_searchable=True
                ),
                Property(
                    name="session_id",
                    data_type=DataType.TEXT,
                    description="ID of the session during which feedback was given",
                    index_filterable=True,
                    index_searchable=True
                ),
                Property(
                    name="question",
                    data_type=DataType.TEXT,
                    description="The question asked by the user",
                    index_filterable=True,
                    index_searchable=True
                ),
                Property(
                    name="response",
                    data_type=DataType.TEXT,
                    description="The response provided by the system",
                    index_filterable=True,
                    index_searchable=True
                ),
                Property(
                    name="feedback",
                    data_type=DataType.TEXT,
                    description="Feedback value, either 'up' or 'down'",
                    index_filterable=True,
                    index_searchable=True
                ),
                Property(
                    name="comment",
                    data_type=DataType.TEXT,
                    description="Optional comment provided by the user",
                    index_filterable=True,
                    index_searchable=True
                )
            ],
            vectorizer_config=None,
        )
    
    def createFeedbackLoop(self, feedbackLoop: FeedbackLoop) -> None:        
        """Create a feedback loop entry in Weaviate"""
        
        self.client.collections.get(config.weaviate_collection_feedback_loop).data.insert(feedbackLoop.model_dump())
        logger.info(f"Feedback loop created for user {feedbackLoop.user_id} in session {feedbackLoop.session_id}")


    def _ensure_collection_document_qa_exists(self):
        """Ensure the 'DocumentQA' collection exists in Weaviate"""

        collection_name = config.weaviate_collection_document_qa

        if collection_name in self.client.collections.list_all().keys():
            logger.info(f"Collection {collection_name} already exists")
            return

        logger.info(f"Creating {collection_name} collection in Weaviate")

        self.client.collections.create(
            name=collection_name,
            properties=[
                Property(name="file_name", data_type=DataType.TEXT),
                Property(name="doc_id", data_type=DataType.TEXT, index_filterable=True),
                Property(name="page", data_type=DataType.INT),
                Property(name="content", data_type=DataType.TEXT),
                Property(name="embedding", data_type=DataType.NUMBER_ARRAY),
            ],
            vectorizer_config=None,
        )

    def upsert_document_qa(self, doc_data: dict, vector: list[float]) -> None:
        """Insert a parsed document chunk into the DocumentQA collection"""

        collection = self.client.collections.get(config.weaviate_collection_document_qa)

        collection.data.insert(
            properties={
                "file_name": doc_data["file_name"],
                "doc_id": doc_data["doc_id"],
                "page": doc_data["page"],
                "content": doc_data["content"],                
            },
            vector=vector
        )

        logger.info(f"[DocumentQA] Inserted doc_id={doc_data['doc_id']} page={doc_data['page']}")


    def search_similar_documents(self, query: str, top_k: int = 3, doc_id: str | None = None) -> list[dict]:
        try:
            logger.info(f"[Weaviate] Searching similar documents for query: {query}")
            if doc_id:
                logger.debug(f"[Weaviate] Filter aktif berdasarkan doc_id: {doc_id}")

            embedded_query = self.doc_processor.embed_text([query])[0]
            collection = self.client.collections.get(config.weaviate_collection_document_qa)

            similar_documents = []

            if doc_id:
                # filter doc_id
                results = collection.query.near_vector(
                    near_vector=embedded_query,
                    limit=top_k,
                    return_metadata=MetadataQuery(distance=True),
                    filters=Filter.by_property("doc_id").equal(doc_id)
                )

                for obj in results.objects:
                    doc = {
                        "content": obj.properties["content"],
                        "file_name": obj.properties.get("file_name"),
                        "page": obj.properties.get("page"),
                        "doc_id": obj.properties.get("doc_id"),
                        "distance": obj.metadata.distance,
                    }
                    similar_documents.append(doc)
            else:
                # Tanpa filter: langsung near_vector
                results = collection.query.near_vector(
                    near_vector=embedded_query,
                    limit=top_k,
                    return_metadata=MetadataQuery(distance=True)
                )

                for obj in results.objects:
                    doc = {
                        "content": obj.properties["content"],
                        "file_name": obj.properties.get("file_name"),
                        "page": obj.properties.get("page"),
                        "doc_id": obj.properties.get("doc_id"),
                        "distance": obj.metadata.distance,
                    }
                    similar_documents.append(doc)

            logger.info(f"[Weaviate] Found {len(similar_documents)} similar documents")
            return similar_documents

        except Exception as e:
            logger.error(f"[Weaviate] Failed to search similar documents: {str(e)}")
            return []

