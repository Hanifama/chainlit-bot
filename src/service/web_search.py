import json
import aiohttp

from typing import Dict, Any
from loguru import logger
from src.advice.error import WebSearchError

class TavilySearchProvider():
    """Implementation of WebSearchProvider using Tavily API"""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.tavily.com/search"
        logger.info("TavilySearchProvider initialized")

    async def search(
            self,
            query: str,
            max_results: int = 3,
            language: str = "id"
    ) -> Dict[str, Any]:
        """
        Perform a web search using Tavily API
        """
        try:
            headers: dict[str, str] = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            }

            payload = {
                "query": query,
                "topic": "general",
                "search_depth": "basic",
                "chunks_per_source": 3,
                "max_results": max_results,
                "include_answer": True,
                "include_raw_content": False,
                "include_images": False,
                "include_image_descriptions": False,
            }

            if language.lower() == "id":
                payload["query"] = f"{query} (in Bahasa Indonesia)"

            async with aiohttp.ClientSession() as session:
                async with session.post(
                        self.base_url,
                        headers=headers,
                        json=payload,
                        timeout=180
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"Tavily API error: {response.status}, {error_text}")
                        raise WebSearchError(f"Tavily search failed with status {response.status}: {error_text}")

                    result = await response.json()

                    logger.info(f"Tavily search completed in {result.get('response_time', 'unknown')} seconds")
                    logger.info(f"Found {len(result.get('results', []))} results for query: {query}")

                    return {
                        "answer": result.get("answer", ""),
                        "results": result.get("results", []),
                        "response_time": result.get("response_time", ""),
                        "query": result.get("query", query)
                    }

        except aiohttp.ClientError as e:
            logger.error(f"Tavily API request failed: {str(e)}")
            raise WebSearchError(f"Failed to connect to Tavily API: {str(e)}")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Tavily API response: {str(e)}")
            raise WebSearchError(f"Invalid response from Tavily API: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error in Tavily search: {str(e)}")
            raise WebSearchError(f"Web search failed: {str(e)}")