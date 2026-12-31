from typing import NotRequired, TypedDict
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.db.database import SessionLocal
from backend.services.rag_service import generate_rag_answer
from backend.services.ticket_service import create_ticket
from genai.llm.factory import get_llm_provider


class SupportState(TypedDict):

    # Input
    question: str
    requester_id: str
    department: NotRequired[str | None]
    top_k: NotRequired[int]

    # Output
    answer: NotRequired[str]
    answerable: NotRequired[bool]
    sources: NotRequired[list[dict]]

    # Workflow Status
    status: NotRequired[str]

    # Ticket
    ticket_id: NotRequired[str]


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

# Node Confirm to Apply Assistant Help
def confirm(state: SupportState, config: RunnableConfig):

    decision = interrupt({
        "answer": state["answer"],
        "question": "Do you want to contact human support?"
    })

    if decision["approved"] is not True:
        return {
            "status": "declined"
        }

    thread_id = UUID(
        str(config["configurable"]["thread_id"])
    )

    # Create ticket and notification event
    ticket_id = create_ticket(
        thread_id=thread_id,
        question=state["question"],
        requester_id=UUID(state["requester_id"]),
        department=state.get("department"),
    )

    return {
        "status": "ticket_requested",
        "ticket_id": str(ticket_id)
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