"""Evidence Graph endpoints: inspect persisted nodes, edges, and claim dependencies."""

from fastapi import APIRouter, HTTPException, status

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.phase4 import AffectedNodesResponse, ClaimGraphResponse

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("/claims/{claim_id}", response_model=ClaimGraphResponse)
def get_claim_graph(claim_id: str, services: ServicesDep) -> ClaimGraphResponse:
    result = services.phase4_repo.get_claim_graph(claim_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim graph node for {claim_id!r} not found",
        )
    claim_node, nodes, edges = result
    return ClaimGraphResponse(
        claim_id=claim_id,
        claim_node=claim_node,
        nodes=nodes,
        edges=edges,
    )


@router.get("/affected", response_model=AffectedNodesResponse)
def get_affected_claims(node_id: str, services: ServicesDep) -> AffectedNodesResponse:
    claim_ids, edges = services.phase4_repo.find_affected_claims(node_id)
    return AffectedNodesResponse(
        root_node_id=node_id,
        affected_claim_ids=claim_ids,
        traversed_edges=edges,
    )
