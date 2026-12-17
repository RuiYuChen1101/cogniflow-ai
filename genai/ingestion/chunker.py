import re

import spacy
from langchain_core.documents import Document
from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine

from genai.embeddings.ollama import embed_texts

nlp = spacy.blank("en")
nlp.add_pipe("sentencizer")


def split_sentences(text: str) -> list[tuple[int, int]]:

    doc = nlp(text)
    spans = []

    for sentence in doc.sents:

        content = sentence.text.strip()

        if not content:
            continue

        start = sentence.start_char
        end = sentence.end_char

        start += len(sentence.text) - len(sentence.text.lstrip())
        end -= len(sentence.text) - len(sentence.text.rstrip())

        # Merge standalone section numbers with the sentence
        if spans:
            previous_start, previous_end = spans[-1]

            previous = text[previous_start:previous_end]

            if re.fullmatch(r"\d+\.", previous):
                spans[-1] = (previous_start, end)
                continue

        spans.append((start, end))

    return spans


# Calculate similarity of vectors
def cosine_similarity(a: list[float], b: list[float]) -> float:

    if not any(a) or not any(b):
        raise ValueError("Cannot compare zero vectors")

    return float(sklearn_cosine([a], [b])[0][0])


def chunk_documents(
    documents: list[Document],
    similarity_threshold: float = 0.6,
    max_chunk_chars: int = 1000
) -> list[Document]:

    if not -1 <= similarity_threshold <= 1:
        raise ValueError("Invalid similarity threshold")

    if max_chunk_chars <= 0:
        raise ValueError("Invalid maximum chunk length")

    chunks = []

    for document in documents:

        text = document.page_content

        #Tuple of Start and End Index of splitted sentence
        spans = split_sentences(text)

        if not spans:
            continue

        sentences = [
            " ".join(text[start:end].split())
            for start, end in spans
        ]

        vectors = (
            embed_texts(sentences, task="clustering")
            if len(sentences) > 1
            else []
        )

        first = 0

        for i in range(1, len(spans) + 1):

            similarity = None

            if i == len(spans):
                reason = "end"

            else:
                similarity = cosine_similarity(
                    vectors[i - 1],
                    vectors[i]
                )

                candidate_length = spans[i][1] - spans[first][0]

                if similarity < similarity_threshold:
                    reason = "semantic"

                elif candidate_length > max_chunk_chars:
                    reason = "length"

                else:
                    #Similar sentences, Skip to form Documents
                    continue

            start = spans[first][0]
            end = spans[i - 1][1]

            chunks.append(
                Document(
                    page_content=text[start:end],
                    metadata={
                        **document.metadata,
                        "start_index": start,
                        "chunk_index": len(chunks),
                        "split_reason": reason,
                        "next_similarity": similarity
                    }
                )
            )

            first = i

    return chunks