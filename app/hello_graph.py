import os
from typing import Annotated
from typing_extensions import TypedDict

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langfuse import get_client
from langfuse.langchain import CallbackHandler
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

load_dotenv()


class State(TypedDict):
    messages: Annotated[list, add_messages]


llm = ChatGroq(model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"), temperature=0)


def chat(state: State) -> dict:
    return {"messages": [llm.invoke(state["messages"])]}


builder = StateGraph(State)
builder.add_node("chat", chat)
builder.add_edge(START, "chat")
builder.add_edge("chat", END)
graph = builder.compile()


def run(prompt: str, user_id: str, session_id: str) -> str:
    handler = CallbackHandler()
    result = graph.invoke(
        {"messages": [("user", prompt)]},
        config={
            "callbacks": [handler],
            "metadata": {
                "langfuse_user_id": user_id,
                "langfuse_session_id": session_id,
            },
        },
    )
    get_client().flush()
    return result["messages"][-1].content


if __name__ == "__main__":
    print(run("Explique en une phrase ce qu'est un backlog Scrum.", "user-1", "thread-1"))