import os, json

from loguru import logger

from chainlit.data.sql_alchemy import SQLAlchemyDataLayer
from chainlit.types import Feedback

from src.model.feedback_loop import FeedbackLoop, FeedbackValue
from src.repository.weaviate_repository import WeaviateRepository
from src.service.git_manager_service import GitManagerService

class CustomDataLayer(SQLAlchemyDataLayer):
    def __init__(
            self,
            conninfo,
            ssl_require = False,
            storage_provider = None,
            user_thread_limit = 1000,
            weaviate_repository: WeaviateRepository = WeaviateRepository(),
            git_manager_service: GitManagerService | None = None,
            show_logger = False
        ):
            super().__init__(
                conninfo,
                ssl_require,
                storage_provider,
                user_thread_limit,
                show_logger,
            )
            
            self.session_id = None
            self.weaviate_repository = weaviate_repository
            self.git_manager_service = git_manager_service

            self.base_dir = '/home/kitagapai/feedback-data'
            self.feedback_file = os.path.join(self.base_dir, "feedback-data.json")
            self.feedback_history_file = os.path.join(self.base_dir, "feedback-history.json")
        
    async def upsert_feedback(self, feedback: Feedback) -> None:
        try:
            result = await super().upsert_feedback(feedback=feedback)
            userId: str | None = await self._get_user_id_by_thread(feedback.threadId)
            
            query = """
                SELECT
                    s1.id as id,
                    s1.input as input,
                    s2.output as output
                FROM steps s1
                LEFT JOIN steps s2 ON s1.id = s2."parentId"
                WHERE s1.id = :id
            """
            params: dict[str, str] = {"id": feedback.forId}
            
            step = await self.execute_sql(query=query, parameters=params)
            
            payload: FeedbackLoop = FeedbackLoop(
                user_id=userId,
                session_id=self.session_id,
                question=step[0].get("input") if step else None,
                response=step[0].get("output") if step else None,
                feedback=FeedbackValue.UP if feedback.value == 1 else FeedbackValue.DOWN,
                comment=feedback.comment or ""
            )
            
            self.save_feedback_to_json_file(feedback=payload)
                          
        except Exception as e:
            logger.error(f"Error in upsert feedback: {e}")
            raise e
        
    def set_session_id(self, session_id: str) -> None:
        self.session_id: str = session_id
        logger.info(f"Session ID set to: {self.session_id}")
        
    
    def save_feedback_to_json_file(self, feedback: FeedbackLoop) -> None:
        try:
            if os.path.exists(self.feedback_file) and os.path.getsize(self.feedback_file) > 0:
                with open(self.feedback_file, "r") as f:
                    old_data = json.load(f)
            else:
                old_data = []

            if isinstance(old_data, dict):
                old_data = [old_data]

            if os.path.exists(self.feedback_history_file) and os.path.getsize(self.feedback_history_file) > 0:
                with open(self.feedback_history_file, "r") as history_file:
                    history_data = json.load(history_file)
            else:
                history_data = []

            history_data.extend(old_data)

            with open(self.feedback_history_file, "w") as history_file:
                json.dump(history_data, history_file, indent=2)

            logger.info(f"Archived {len(old_data)} feedbacks to {self.feedback_history_file}")

            with open(self.feedback_file, "w") as f:
                json.dump([feedback.model_dump()], f, indent=2)

            logger.info(f"Saved new feedback to {self.feedback_file}")

            self.git_manager_service.commit_and_push()

        except Exception as e:
            logger.error(f"Error saving feedback to JSON: {e}")
