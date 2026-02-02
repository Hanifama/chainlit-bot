from langchain_community.document_loaders import (
    PyPDFLoader,
    UnstructuredWordDocumentLoader,
    TextLoader
)
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings

import requests
import tempfile
import os

class DocumentProcessor:
    def __init__(self, chunk_size=1000, chunk_overlap=150,
                 embedding_model="sentence-transformers/all-MiniLM-L6-v2"):
        """
        Initialize processor with default chunking and embedding settings.
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.embedding_model = embedding_model
        self._embedder = None 

    @property
    def embedder(self):
        """Lazy initialization untuk HuggingFaceEmbeddings"""
        if self._embedder is None:
            print("DEBUG: Inisialisasi HuggingFaceEmbeddings...")
            self._embedder = HuggingFaceEmbeddings(model_name=self.embedding_model)
        return self._embedder

    def extract_text_chunks(self, file_or_path):
        """
        Load document from path or URL and split into chunks.
        """
        if os.path.isfile(file_or_path):
            temp_path = file_or_path
            ext = os.path.splitext(file_or_path)[-1].lower()
        elif isinstance(file_or_path, str) and file_or_path.startswith("http"):
            response = requests.get(file_or_path)
            response.raise_for_status()
            ext = os.path.splitext(file_or_path)[-1].lower()
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_file:
                tmp_file.write(response.content)
                temp_path = tmp_file.name
            print("DEBUG: File berhasil diunduh:", temp_path)
        else:
            raise ValueError(f"Invalid path or URL: {file_or_path}")

        try:
            if ext == ".pdf":
                loader = PyPDFLoader(temp_path)
            elif ext == ".docx":
                loader = UnstructuredWordDocumentLoader(temp_path)
            elif ext == ".txt":
                loader = TextLoader(temp_path)
            else:
                raise ValueError(f"Unsupported file type: {ext}")

            documents = loader.load()
        except Exception as e:
            raise RuntimeError(f"Gagal memuat dokumen: {e}")

        print(f"DEBUG: Jumlah dokumen yang dimuat: {len(documents)}")

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap
        )
        return splitter.split_documents(documents)

    def embed_text(self, text_chunks):
        """
        Convert chunks of text (Document objects or strings) into embeddings.
        """
        print(f"DEBUG: text_chunks type = {type(text_chunks)}")
        print(f"DEBUG: first element type = {type(text_chunks[0])}")
        print(f"DEBUG: first element = {text_chunks[0]}")

        if isinstance(text_chunks[0], str):
            texts = text_chunks
        else:
            texts = [chunk.page_content for chunk in text_chunks]

        return self.embedder.embed_documents(texts)