"""Publication policy for extracted numeric facts."""

from sentra_api.contracts.atlas import DocumentVersion, FinancialFact


def fact_is_publishable(fact: FinancialFact, document: DocumentVersion) -> bool:
    """External extraction needs a source-cell check before numeric publication.

    Synthetic records remain usable for clearly labelled offline demonstrations.
    Source-level eligibility is checked separately by Shield and time filtering.
    """
    return document.is_synthetic or fact.is_hand_checked
