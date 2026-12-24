import httpx

from backend.core.config import settings


def embed_texts(
    texts: list[str],
    task: str = "search_document"
) -> list[list[float]]:

    embeddings = []
    batch_size = 32

    for start in range(0, len(texts), batch_size):

        # 32 Sentences in every process
        batch = texts[start:start + batch_size]

        inputs = [
            f"{task}: {text}"
            for text in batch
        ]

        response = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/embed",
            json={
                "model": settings.embedding_model,
                "input": inputs,
                "truncate": False
            },
            timeout=120.0
        )

        response.raise_for_status()

        vectors = response.json()["embeddings"]

        if len(vectors) != len(batch):
            raise ValueError("Invalid number of embeddings")

        embeddings.extend(vectors)

    return embeddings