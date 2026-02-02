import os
import chainlit as cl

from dotenv import load_dotenv

load_dotenv()

import shutil

from chainlit.data.sql_alchemy import SQLAlchemyDataLayer
from chainlit.data.storage_clients.s3 import S3StorageClient
from chainlit.types import ThreadDict

from loguru import logger

from src.utils.command import commands
from src.settings.settings import OLLAMA_MODEL, bucket_name, aws_access_key, aws_secret_key, aws_region, aws_endpoint, tavily_api_key
from src.service.ollama_service import OllamaService
from src.service.web_search import TavilySearchProvider
from src.advice.error import WebSearchError
from src.service.feedback_collector_service import CustomDataLayer
from src.service.api_service import ApiService
from src.service.git_manager_service import GitManagerService
from src.service.document_qa_service import DocumentQAService

storage_client = S3StorageClient(
    bucket=bucket_name,
    region_name=aws_region,
    aws_access_key_id=aws_access_key,
    aws_secret_access_key=aws_secret_key,
    endpoint_url=aws_endpoint,
)

git_manager_service = GitManagerService(
    name=os.getenv("GIT_NAME"),
    token=os.getenv("GIT_ACCESS_TOKEN"),
    repo_url=os.getenv("GIT_URL_REPOSITORY"),
)

customDataLayer = CustomDataLayer(
    conninfo=os.getenv("DATABASE_URL"),
    storage_provider=storage_client,
    git_manager_service=git_manager_service,
)

ollamaService = OllamaService(model=OLLAMA_MODEL, ollama_host=os.getenv("OLLAMA_HOST"))
tavily_web_search = TavilySearchProvider(api_key=tavily_api_key)
api_service = ApiService()
doc_service = DocumentQAService()

@cl.oauth_callback
def auth_callback(provider_id: str, token: dict, raw_user_info: cl.User):
    email = raw_user_info.get("email")
    name = raw_user_info.get("name")

    return cl.User(
        identifier=email,
        metadata={
            "provider": provider_id,
            "name": name,
            "email": email,
        },
    )
    
@cl.on_chat_start
async def on_chat_start():
    await cl.context.emitter.set_commands(commands)
    session_id = cl.user_session.get("id")
    
    customDataLayer.set_session_id(session_id)
    cl.user_session.set("chat_history", [])
    
@cl.data_layer
def get_data_layer() -> SQLAlchemyDataLayer:
    return customDataLayer

@cl.on_chat_resume
async def on_chat_resume(thread: ThreadDict):
    cl.user_session.set("chat_history", [])

    for message in thread["steps"]:
        if message["type"] == "user_message":
            cl.user_session.get("chat_history").append(
                {"role": "user", "content": message["output"], "is_bot": False}
            )
        elif message["type"] == "assistant_message":
            cl.user_session.get("chat_history").append(
                {"role": "assistant", "content": message["output"], "is_bot": True}
            )
            
async def process_search_and_respond(user_query: str, cb: cl.Message):
    try:        
        search_results = await tavily_web_search.search(
            user_query,
            os.getenv("WEB_SEARCH_MAX_RESULTS"),
            "id"
        )

        ollama_response = await ollamaService.generate_natural_language_response(
            user_query=user_query,
            search_results=search_results,
        )

        assistant_response = ""
        for chunk in ollama_response:
            content = chunk.get("message", {}).get("content", "")
            if content:
                assistant_response += content
                await cb.stream_token(content)

        chat_history = cl.user_session.get("chat_history")
        chat_history.append({'role': 'assistant', 'content': assistant_response})
    except WebSearchError as e:
        error_message = f"Terjadi kesalahan saat mencari web: {e}"
        await cl.Message(content=error_message).send()
        logger.error(error_message)
    except Exception as e:
        error_message = f"Terjadi kesalahan tak terduga saat memproses pencarian: {e}"
        await cl.Message(content=error_message).send()
        logger.error(error_message)

            
@cl.action_callback("continue_search")
async def on_continue_search(action: cl.Action):
    cb = cl.Message(content="")
    await cb.send()
    
    await process_search_and_respond(action.payload.get("value"), cb)
    await cb.update()
    
    await action.remove()

@cl.action_callback("stop_search")
async def on_stop_search(action: cl.Action):
    await action.remove()
    await cl.Message(content="Pencarian dihentikan.").send()

@cl.on_message
async def on_message(message: cl.Message):
    await cl.context.emitter.set_commands(commands)
    
    user_info = {
        "name": cl.user_session.get("name", "User"),
        "title": "string",
        "timezone": "Asia/Jakarta"
    }
        
    chat_history_from_session = cl.user_session.get("chat_history", [])
    formatted_chat_histories = []
    for chat_item in chat_history_from_session:
        is_bot = True if chat_item.get("role") == "assistant" else False
        formatted_chat_histories.append({
            "content": chat_item.get("content"),
            "isBot": is_bot
        })
    
    cb = cl.Message(content="")
    await cb.send()

    if message.elements:
        for element in message.elements:
            if element.type == "file":
                try:
                    await cl.Message(content=f"📤 Mengunggah dan memproses dokumen `{element.name}`...").send()
                    file_path = element.path
                    result = doc_service.upload_and_index_document(file_path, element.name)

                    logger.info(f"Hasil indexing dokumen: {result}")

                    # Session doc_id
                    doc_id = result.get("doc_id")
                    if doc_id:
                        cl.user_session.set("last_uploaded_doc_id", doc_id)
                        logger.info(f"Doc ID `{doc_id}` berhasil disimpan ke session.")
                    else:
                        logger.warning("⚠️ Tidak ada doc_id yang dikembalikan dari fungsi upload_and_index_document.")

                    # delete file local after succes upload
                    try:
                        if os.path.exists(file_path):
                            os.remove(file_path)
                            logger.debug(f"File lokal {file_path} berhasil dihapus setelah upload.")

                            folder_path = os.path.dirname(file_path)
                            try:
                                shutil.rmtree(folder_path)
                                logger.debug(f"Folder {folder_path} berhasil dihapus setelah file dihapus.")
                            except Exception as e:
                                logger.warning(f"Gagal menghapus folder {folder_path}: {e}")
                    except Exception as e:
                        logger.warning(f"Gagal menghapus file lokal {file_path}: {e}")

                    cl.user_session.set("last_uploaded_doc", element.name)
                    logger.info(f"Nama dokumen `{element.name}` berhasil disimpan ke session.")

                    await cl.Message(content=f"✅ Dokumen `{element.name}` berhasil diunggah dan diindeks!").send()
                except Exception as e:
                    logger.error(f"Gagal memproses dokumen: {e}")
                    await cl.Message(content=f"❌ Gagal memproses dokumen `{element.name}`: {str(e)}").send()



    if message.command == "Document QA":
        try:
            logger.info(f"User mengirim pertanyaan untuk Document QA: {message.content}")

            # get doc_id session
            doc_id = cl.user_session.get("last_uploaded_doc_id")
            logger.info(f"Doc ID yang ditemukan di session: {doc_id}")

            if not doc_id:
                await cl.Message(content="⚠️ Anda belum mengunggah dokumen yang ingin ditanyakan.").send()
                logger.warning("Pertanyaan Document QA dikirim tanpa ada doc_id tersimpan di session.")
                return

            msg = cl.Message(content="")
            await msg.send()

            full_response = ""

            async for chunk in doc_service.ask_question(message.content, doc_id):
                full_response += chunk
                await msg.stream_token(chunk)

            await msg.update()

            cl.user_session.get("chat_history").append({
                "role": "user",
                "content": message.content,
                "is_bot": False
            })
            cl.user_session.get("chat_history").append({
                "role": "assistant",
                "content": full_response,
                "is_bot": True
            })

        except Exception as e:
            logger.error(f"Gagal jawab dari dokumen: {e}")
            await cl.Message(content="❌ Gagal menjawab dari dokumen.").send()
        return
    
    if message.command == "Search":
        check_query_user = await ollamaService.check_unsafe_data(message.content)
        
        if check_query_user.get('status') == True:
            actions = [
                cl.Action(
                    name="continue_search",
                    label="Lanjutkan Pencarian",
                    description="Lanjutkan",
                    payload={"value": message.content},
                    icon="circle-check-big"
                ),
                cl.Action(
                    name="stop_search",
                    label="Hentikan Pencarian",
                    description="Stop pencarian",
                    payload={},
                    icon="refresh-cw-off"
                )
            ]

            await cl.Message(
                content=f"{check_query_user.get('message')}. Apakah Anda ingin melanjutkan atau menghentikannya?",
                actions=actions
            ).send()
        else:
            await process_search_and_respond(message.content, cb)
            await cb.update()
        
    else:
        assistant_response = ""
        async for chunk in api_service.stream_chat_response(
            chat_id="string",
            user_info=user_info,
            chat_histories=formatted_chat_histories,
            new_prompt=message.content,
            title="string"
        ):
            assistant_response += chunk
            await cb.stream_token(chunk)

        cl.user_session.get("chat_history").append({
            "role": "user",
            "content": message.content,
            "is_bot": False
        })

        cl.user_session.get("chat_history").append({
            "role": "assistant",
            "content": assistant_response,
            "is_bot": True
        })

        await cb.update()
        
        # stream = await ollamaService.chat_with_ollama(chat_history)

        # assistant_response = ""
        # for chunk in stream:
        #     content = chunk.get("message", {}).get("content", "")
        #     if content:
        #         assistant_response += content
        #         await cb.stream_token(content)

        # chat_history.append({'role': 'assistant', 'content': assistant_response})
        # await cb.update()
