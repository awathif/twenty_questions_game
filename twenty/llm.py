import json
import re
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, ValidationError

from twenty.settings import openai_settings

class BadReply(RuntimeError):
    pass

@lru_cache
def get_llm():
    options = openai_settings()
    return ChatOpenAI(model=options["model"], api_key=options["api_key"], temperature=1)

def ask(system: str, user: str):
    return str(get_llm().invoke([SystemMessage(system), HumanMessage(user)]).text).strip()

def ask_json(system: str, user: str, shape: type[BaseModel], tries: int = 2):
    rule = "\nReply with only a JSON object with the fields: " + ", ".join(shape.model_fields)+ "."
    for _ in range(tries):
        found = re.search(r"\{.*\}", ask(system + rule, user), re.DOTALL)
        try:
            return shape.model_validate(json.loads(found.group(0)))
        except (AttributeError, json.JSONDecodeError, ValidationError):
            continue
    raise BadReply(f"No valid {shape.__name__} in the model's answers")
