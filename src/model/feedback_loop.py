import uuid
from enum import Enum
from pydantic import BaseModel

class FeedbackValue(str, Enum):
    """Enum for feedback values."""
    UP: str = "up"
    DOWN: str = "down"

class FeedbackLoop(BaseModel):
    """Feedback loop model to handle user feedback interactions."""
    feedback_id: str = str(uuid.uuid4())
    user_id: str
    session_id: str
    question: str
    response: str
    feedback: FeedbackValue
    comment: str