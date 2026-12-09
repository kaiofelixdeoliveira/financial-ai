from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.application.query_reviews import QueryReviewsUseCase
from financial_ai.application.submit_human_review import (
    AnalysisNotCompletedError,
    AnalysisNotFoundError,
    AnalysisProposalMismatchError,
    SubmitHumanReviewUseCase,
)
from financial_ai.application.submit_human_review import (
    ProposalNotFoundError as SubmitProposalNotFoundError,
)
from financial_ai.domain.entities.human_review import (
    HumanReview,
    ReviewDecision,
    ReviewerRole,
)
from financial_ai.infrastructure.repositories.credit_analysis_repository import (
    CreditAnalysisRepository,
)
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)
from financial_ai.infrastructure.repositories.human_review_repository import (
    HumanReviewRepository,
)

router = APIRouter(tags=["reviews"])


class SubmitReviewRequest(BaseModel):
    analysis_id: UUID
    reviewer_id: str
    reviewer_role: ReviewerRole
    decision: ReviewDecision
    justification: str


@router.post("/proposals/{proposal_id}/reviews", status_code=201)
async def submit_review(
    proposal_id: UUID, body: SubmitReviewRequest, request: Request
) -> JSONResponse:
    session_factory = request.app.state.session_factory
    use_case = SubmitHumanReviewUseCase(
        session_factory,
        CreditProposalRepository(),
        CreditAnalysisRepository(),
        HumanReviewRepository(),
    )
    try:
        review = await use_case.execute(
            proposal_id=proposal_id,
            analysis_id=body.analysis_id,
            reviewer_id=body.reviewer_id,
            reviewer_role=body.reviewer_role,
            decision=body.decision,
            justification=body.justification,
        )
    except (SubmitProposalNotFoundError, AnalysisNotFoundError):
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "PROPOSAL_NOT_FOUND",
                    "message": f"Proposal {proposal_id} not found",
                    "trace_id": "",
                }
            },
        )
    except AnalysisProposalMismatchError:
        raise HTTPException(
            status_code=422,
            detail={
                "error": {
                    "code": "ANALYSIS_PROPOSAL_MISMATCH",
                    "message": "The analysis does not belong to this proposal",
                    "trace_id": "",
                }
            },
        )
    except AnalysisNotCompletedError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "error": {
                    "code": "ANALYSIS_NOT_COMPLETED",
                    "message": str(exc),
                    "trace_id": "",
                }
            },
        )
    return JSONResponse(
        status_code=201,
        content=_serialize_review_response(review),
    )


@router.get("/proposals/{proposal_id}/reviews")
async def list_reviews(proposal_id: UUID, request: Request) -> JSONResponse:
    session_factory = request.app.state.session_factory
    use_case = QueryReviewsUseCase(
        CreditProposalRepository(),
        HumanReviewRepository(),
        session_factory,
    )
    try:
        reviews = await use_case.execute(proposal_id)
    except ProposalNotFoundError:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "PROPOSAL_NOT_FOUND",
                    "message": f"Proposal {proposal_id} not found",
                    "trace_id": "",
                }
            },
        )
    return JSONResponse(
        content={"reviews": [_serialize_review(r) for r in reviews]}
    )


def _serialize_review_response(review: HumanReview) -> dict:
    return {
        "review_id": str(review.review_id),
        "proposal_id": str(review.proposal_id),
        "analysis_id": str(review.analysis_id),
        "reviewer_role": review.reviewer_role.value,
        "decision": review.decision.value,
        "created_at": review.created_at.isoformat(),
    }


def _serialize_review(review: HumanReview) -> dict:
    return {
        "review_id": str(review.review_id),
        "proposal_id": str(review.proposal_id),
        "analysis_id": str(review.analysis_id),
        "reviewer_id": review.reviewer_id,
        "reviewer_role": review.reviewer_role.value,
        "decision": review.decision.value,
        "justification": review.justification,
        "created_at": review.created_at.isoformat(),
    }
