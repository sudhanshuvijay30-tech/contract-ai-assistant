from typing import TypedDict

from app.schemas.contracts import AgentTrace, Clause, DueDiligenceFinding, Obligation
from app.services.legal_review import LegalDueDiligence, ObligationExtractor
from app.storage.contract_store import ContractStore


class LegalReviewState(TypedDict, total=False):
    contract_id: str
    clauses: list[Clause]
    obligations: list[Obligation]
    findings: list[DueDiligenceFinding]
    agent_trace: list[AgentTrace]


class ContractLegalReviewWorkflow:
    def __init__(
        self,
        store: ContractStore,
        obligation_extractor: ObligationExtractor,
        due_diligence: LegalDueDiligence,
    ):
        self.store = store
        self.obligation_extractor = obligation_extractor
        self.due_diligence = due_diligence

    async def run(self, contract_id: str, clauses: list[Clause]) -> LegalReviewState:
        try:
            from langgraph.graph import END, START, StateGraph
        except ImportError as exc:
            raise RuntimeError("langgraph is required for legal review workflows") from exc

        graph = StateGraph(LegalReviewState)
        graph.add_node("obligation_extraction_agent", self._extract_obligations)
        graph.add_node("due_diligence_agent", self._check_due_diligence)
        graph.add_node("review_persistence_agent", self._persist_review)
        graph.add_edge(START, "obligation_extraction_agent")
        graph.add_edge("obligation_extraction_agent", "due_diligence_agent")
        graph.add_edge("due_diligence_agent", "review_persistence_agent")
        graph.add_edge("review_persistence_agent", END)
        return await graph.compile().ainvoke(
            {"contract_id": contract_id, "clauses": clauses, "agent_trace": []}
        )

    async def _extract_obligations(self, state: LegalReviewState) -> LegalReviewState:
        obligations = self.obligation_extractor.extract(state["contract_id"], state["clauses"])
        return {
            "obligations": obligations,
            "agent_trace": [
                *state.get("agent_trace", []),
                AgentTrace(
                    agent_name="Obligation Extraction Agent",
                    summary=(
                        f"Extracted {len(obligations)} candidate obligation(s) "
                        "with source evidence."
                    ),
                ),
            ],
        }

    async def _check_due_diligence(self, state: LegalReviewState) -> LegalReviewState:
        findings = self.due_diligence.check(state["contract_id"], state["clauses"])
        missing = sum(item.status.value == "missing" for item in findings)
        return {
            "findings": findings,
            "agent_trace": [
                *state.get("agent_trace", []),
                AgentTrace(
                    agent_name="Due Diligence Agent",
                    summary=(
                        f"Reviewed {len(findings)} checklist item(s); {missing} require follow-up."
                    ),
                ),
            ],
        }

    async def _persist_review(self, state: LegalReviewState) -> LegalReviewState:
        self.store.save_obligations(state["contract_id"], state["obligations"])
        self.store.save_due_diligence(state["contract_id"], state["findings"])
        return {
            "agent_trace": [
                *state.get("agent_trace", []),
                AgentTrace(
                    agent_name="Legal Review Persistence Agent",
                    summary=(
                        "Persisted obligation and due-diligence findings for reviewer workflows."
                    ),
                ),
            ]
        }
