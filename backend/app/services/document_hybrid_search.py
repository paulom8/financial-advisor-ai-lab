"""Combine keyword and semantic document rankings."""

from app.services.document_embeddings import SemanticPassage
from app.services.document_rag import PASSAGE_LIMIT, DocumentSection, Passage

RRF_RANK_CONSTANT = 60


class HybridPassage(DocumentSection):
    score: float


def hybrid_rank(
    keyword: list[Passage], semantic: list[SemanticPassage],
) -> list[HybridPassage]:
    """Fuse the two rankings with equal-weight reciprocal rank fusion."""
    merged: dict[str, HybridPassage] = {}
    for ranking in (keyword, semantic):
        for rank, passage in enumerate(ranking, start=1):
            if passage.id not in merged:
                merged[passage.id] = HybridPassage(
                    **passage.model_dump(exclude={"score"}), score=0.0,
                )
            merged[passage.id].score += 1 / (RRF_RANK_CONSTANT + rank)

    return sorted(merged.values(), key=lambda passage: (-passage.score, passage.id))[:PASSAGE_LIMIT]
