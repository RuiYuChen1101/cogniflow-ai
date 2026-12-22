from typing import NotRequired, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.database import SessionLocal
from backend.rag_service import generate_rag_answer
from genai.llm.factory import get_llm_provider


class SupportState(TypedDict):

    # Input
    question: str
    department: NotRequired[str | None]
    top_k: NotRequired[int]

    # Output
    answer: NotRequired[str]
    answerable: NotRequired[bool]
    sources: NotRequired[list[dict]]

    # Workflow Status
    status: NotRequired[str]


def rag_node(state: SupportState):

    with SessionLocal() as db:

        result = generate_rag_answer(
            db=db,
            provider=get_llm_provider(),
            question=state["question"],
            department=state.get("department"),
            top_k=state.get("top_k", 3)
        )

    # Transform RAGResult format to dict, update to state output key
    return result.model_dump(mode="json")


# State Decision After Answer
def route_after_rag(state: SupportState) -> str:

    if state["answerable"]:
        return "respond"

    return "confirm"

# Node response
def respond(state: SupportState):

    return {
        "status": "answered"
    }

# Node human confirm
def confirm(state: SupportState):

    approved = interrupt({
        "answer": state["answer"],
        "question": "Do you want to contact human support?"
    })

    if approved is True:

        return {
            "status": "ticket_requested"
        }

    return {
        "status": "declined"
    }


def build_workflow(checkpointer=None):

    if checkpointer is None:
        checkpointer= InMemorySaver()

    graph = StateGraph(SupportState)

    graph.add_node("rag", rag_node)
    graph.add_node("respond", respond)
    graph.add_node("confirm", confirm)

    graph.add_edge(START, "rag")
    graph.add_conditional_edges(
        "rag",
        route_after_rag,
        ["respond", "confirm"]
    )

    graph.add_edge("respond", END)

    graph.add_edge("confirm", END)

    return graph.compile( checkpointer=checkpointer)