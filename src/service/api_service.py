import os
import httpx

from loguru import logger
from typing import AsyncGenerator, Dict, Any, List, Optional

class ApiService:
    def __init__(self):
        self.base_url = os.getenv("KITAGAPAI_API_BASE_URL", "http://167.205.66.18:8006/api/v1")
        self.ewide_api_key = os.getenv("KITAGAPAI_API_KEY", "123")
        self.client = httpx.AsyncClient(base_url=self.base_url, timeout=60.0)
        
        logger.info(f"ApiService initialized with base URL: {self.base_url}")
        
    async def stream_chat_response(
        self,
        chat_id: str,
        user_info: Dict[str, str],
        chat_histories: List[Dict[str, Any]],
        new_prompt: str,
        title: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        payload = {
            "ewId": "string",
            "chatId": chat_id,
            "userInfo": user_info,
            "chatHistories": chat_histories,
            "newPrompt": new_prompt,
            "stream": True,
        }
        if title:
            payload["title"] = title

        url = "/chat/stream?limit_list=5"

        headers = {
            "Content-Type": "application/json",
            "Authorization": self.ewide_api_key
        }
        
        try:
            async with self.client.stream("POST", url, json=payload, headers=headers) as response:
                response.raise_for_status()

                async for chunk in response.aiter_text():
                    if chunk == "[DONE]":
                        logger.info("API stream finished: [DONE] received.")
                        await response.aclose() 
                        break
                    elif chunk.startswith("[ERROR]"):
                        logger.error(f"API stream error: {chunk}")
                        yield f"Terjadi kesalahan dari API: {chunk}"
                        await response.aclose() 
                        break
                    else:
                        yield chunk

        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error during streaming: {e.response.status_code} - {e.response.text}")
            yield f"Terjadi kesalahan HTTP: {e.response.status_code} - {e.response.text}"
        except httpx.RequestError as e:
            logger.error(f"Network error during streaming: {e}")
            yield f"Terjadi kesalahan jaringan: {e}"
        except Exception as e:
            logger.error(f"Unexpected error during API streaming: {e}")
            yield f"Terjadi kesalahan tak terduga: {e}"
