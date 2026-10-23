"""ORM 模型集合，导入即注册到 Base.metadata。"""

from app.models.associations import card_tag
from app.models.card import Card
from app.models.conversation import Conversation, Message
from app.models.insight import InsightReport
from app.models.link import Link
from app.models.tag import Tag

__all__ = ["Card", "Tag", "Link", "card_tag", "Conversation", "Message", "InsightReport"]
