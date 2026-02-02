import os
import json
import asyncio
import ollama
from typing import Iterator, List, Dict, Any

from loguru import logger

class OllamaService:
    def __init__(self, model: str, ollama_host: str = None):
        self.model = model
        if ollama_host:
            os.environ["OLLAMA_HOST"] = ollama_host
        logger.info(f"OllamaService initialized with model: {self.model} and host: {os.getenv('OLLAMA_HOST', 'default')}")

    def _generate_chunks_sync(self, messages_to_ollama) -> Iterator[ollama.ChatResponse]:
            return ollama.chat(
                model=self.model,
                messages=messages_to_ollama,
                stream=True,
                options={'stop': ['<|im_end|>']}
            )
            
    async def _stream_handler(self, message: any) -> Iterator[ollama.ChatResponse]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: self._generate_chunks_sync(message))

    async def generate_natural_language_response(self, user_query: str, search_results: Dict[str, Any]) -> Iterator[ollama.ChatResponse]:
        prompt_for_ollama = (
            f"Anda adalah asisten AI yang ahli dalam merangkum informasi dari hasil pencarian web. "
            f"Tugas Anda adalah menjawab pertanyaan pengguna secara ringkas, akurat, dan dalam bahasa yang mudah dimengerti, "
            f"berdasarkan informasi yang disediakan di bawah ini. Pastikan jawaban Anda langsung relevan dengan pertanyaan.\n\n"
            f"### Pertanyaan Pengguna:\n"
            f"'{user_query}'\n\n"
            f"### Informasi Hasil Pencarian Web:\n"
            f"{search_results}\n"
            f"-----------------------------------------\n\n"
            f"Berdasarkan informasi di atas, jawablah pertanyaan pengguna dengan jelas dan singkat. "
            f"Sertakan poin-poin paling penting. Jika ada beberapa sumber yang menyebutkan hal yang sama, cukup sebutkan sekali. "
            f"Apabila Anda mengutip atau merujuk informasi spesifik dari salah satu sumber, "
            f"Anda bisa menyebutkan judul sumber atau URL-nya."
        )

        messages_for_ollama = [
            {'role': 'user', 'content': prompt_for_ollama}
        ]
        
        return await self._stream_handler(message=messages_for_ollama)

    async def chat_with_ollama(self, chat_history: List[Dict[str, str]]) -> Iterator[ollama.ChatResponse]:        
        return await self._stream_handler(chat_history)
    
    async def check_unsafe_data(self, user_query: str) -> Dict[str, Any]:
        """
        Memeriksa apakah query user mengandung data sensitif seperti password, API key, dll.
        
        Args:
            user_query (str): Query atau teks dari user yang akan diperiksa
            
        Returns:
            Dict[str, Any]: {"status": bool, "message": str}
        """
        try:
            system_prompt = """
            You are a security assistant. Carefully analyze the following user input. Your task is to determine whether it contains sensitive information that should NOT be shared, including:

            - Passwords (e.g., DB_PASSWORD=..., password=123, pwd=...)
            - API Keys (e.g., API_KEY=..., sk-..., apikey=...)
            - Environment variables (e.g., .env file contents)
            - Authentication tokens (e.g., bearer tokens, access_token=...)
            - Secrets or confidential configuration (e.g., secret_key=...)
            - Database connection strings
            - Private keys or certificates
            - Email addresses with passwords
            - Any credential-like patterns

            🔒 IMPORTANT:
            - Be **strict** and assume any variable that looks like a secret (e.g., contains "key", "token", "password", "secret", or starts with "sk-") is sensitive.
            - Do NOT ignore short examples; even a single key-value pair can be unsafe.
            - Consider patterns like: key=value, "key": "value", key: value

            Respond **strictly in Indonesian language**.

            You must use the security_assessment tool to provide your assessment.
            """

            user_prompt = f"""
            Analyze this text for sensitive data:
            
            "{user_query}"
            
            Call the security_assessment tool with your findings.
            """

            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "security_assessment",
                        "description": "Provide security assessment of the text",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "status": {
                                    "type": "boolean",
                                    "description": "Whether the text contains sensitive data"
                                },
                                "message": {
                                    "type": "string",
                                    "description": "Detailed message in Indonesian about what sensitive data was found (if any)"
                                },
                            },
                            "required": ["status", "message"]
                        }
                    }
                }
            ]

            messages_for_ollama: list[dict[str, str]] = [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt}
            ]

            loop: asyncio.AbstractEventLoop = asyncio.get_event_loop()
            
            response: ollama.ChatResponse = await loop.run_in_executor(None, lambda: ollama.chat(
                model=self.model,
                messages=messages_for_ollama,
                tools=tools,
                stream=False,
                options={'stop': ['<|im_end|>']}
            ))
            
            if hasattr(response, 'message') and hasattr(response.message, 'tool_calls'):
                tool_calls = response.message.tool_calls
                if tool_calls:
                    tool_call = tool_calls[0]
                    if hasattr(tool_call, 'function') and hasattr(tool_call.function, 'arguments'):
                        args = tool_call.function.arguments 
                        
                        status = args.get('status', False)
                        message = args.get('message', '')
                        
                        message = message
                        
                        return {
                            "status": status,
                            "message": message,
                        }
            
            content: str | None = response.message.content if hasattr(response, 'message') else str(response)
                        
            content_dict = json.loads(content)
            parameters = content_dict["parameters"]
            
            return {
                "status": parameters["status"],
                "message": parameters["message"],
            }
            
        except Exception as e:
            logger.error(f"Error checking unsafe data: {str(e)}")
            return {
                "status": False,
                "message": "Terjadi kesalahan saat memeriksa data sensitif.",
            }

    async def stream_answer_from_document(self, question: str, context: List[str]):
        doc_content = "\n\n".join(context)

        system_prompt = (
        "Kamu adalah asisten AI untuk menjawab pertanyaan berdasarkan dokumen yang diberikan. "
        "Ikuti ketentuan berikut:\n"
        "- Jangan mengarang jawaban di luar dokumen.\n"
        "- Jika jawaban tidak ada di dokumen, balas: 'Informasi tidak tersedia dalam dokumen.'\n"
        "- Jawab dengan ringkas, jelas, dan dalam bahasa formal.\n"
        )

        user_prompt: str = (
            f"### Dokumen:\n{doc_content}\n\n"
            f"### Pertanyaan:\n{question}\n\n"
            f"Berikan jawaban yang jelas dan relevan berdasarkan dokumen di atas."
        )

        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        try:
            response = await self._stream_handler(messages)

            for chunk in response:
                if hasattr(chunk, "message") and chunk.message:
                    content_part = chunk.message.get("content", "")
                    if content_part:
                        yield content_part

        except Exception as e:
            logger.error(f"[ERROR] Gagal streaming jawaban dokumen: {e}")
            yield "⚠️ Terjadi kesalahan saat menjawab pertanyaan."



