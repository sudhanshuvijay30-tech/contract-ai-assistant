import re

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.graphs.contract_graph import (
    ClauseComparisonWorkflow,
    ContractIngestionWorkflow,
    ContractQuestionWorkflow,
    RiskAnalysisWorkflow,
)
from app.graphs.legal_review_graph import ContractLegalReviewWorkflow
from app.schemas.contracts import (
    AIProvider,
    AskContractRequest,
    AskContractResponse,
    AuditEvent,
    ClauseComparisonRequest,
    ClauseComparisonResponse,
    ClauseListResponse,
    ContractMetadata,
    ContractRecord,
    ContractUploadResponse,
    DueDiligenceResponse,
    DueDiligenceStatus,
    Obligation,
    ObligationListResponse,
    ObligationStatus,
    PortfolioQuestionRequest,
    PortfolioQuestionResponse,
    RiskAnalysisRequest,
)
from app.services.ai import ContractAIService
from app.services.clause_parser import ClauseParser
from app.services.comparison import ClauseComparator
from app.services.legal_review import LegalDueDiligence, ObligationExtractor
from app.services.metadata import ContractMetadataExtractor
from app.services.pdf import PDFTextExtractor
from app.services.reports import build_contract_report
from app.services.risk_rules import RiskRuleEngine
from app.storage.contract_store import ContractStore
from app.storage.vector_store import ContractVectorRepository


class ContractService:
    def __init__(
        self,
        settings: Settings,
        store: ContractStore,
        vector_repository: ContractVectorRepository,
        ai_service: ContractAIService,
        clause_parser: ClauseParser,
        pdf_extractor: PDFTextExtractor,
        metadata_extractor: ContractMetadataExtractor,
    ):
        self.settings = settings
        self.store = store
        self.vector_repository = vector_repository
        self.ai_service = ai_service
        self.clause_parser = clause_parser
        self.pdf_extractor = pdf_extractor
        self.metadata_extractor = metadata_extractor
        self.obligation_extractor = ObligationExtractor()
        self.legal_due_diligence = LegalDueDiligence()
        self.legal_review_workflow = ContractLegalReviewWorkflow(
            store, self.obligation_extractor, self.legal_due_diligence
        )
        self.risk_rules = RiskRuleEngine()
        self.comparator = ClauseComparator()

    async def ingest_pdf(
        self,
        filename: str,
        content_type: str,
        content: bytes,
        use_ai: bool,
        llm_provider: AIProvider | None = None,
        llm_model: str | None = None,
        metadata: ContractMetadata | None = None,
        actor: str = "system",
    ) -> ContractUploadResponse:
        workflow = ContractIngestionWorkflow(
            settings=self.settings,
            store=self.store,
            vector_repository=self.vector_repository,
            ai_service=self.ai_service,
            clause_parser=self.clause_parser,
            pdf_extractor=self.pdf_extractor,
            metadata_extractor=self.metadata_extractor,
        )
        response = await workflow.run(
            filename,
            content_type,
            content,
            use_ai,
            llm_provider,
            llm_model,
            metadata,
        )
        clauses = self.store.get_clauses(response.contract.id)
        review_state = await self.legal_review_workflow.run(response.contract.id, clauses)
        response = response.model_copy(
            update={
                "agent_trace": [
                    *response.agent_trace,
                    *review_state.get("agent_trace", []),
                ]
            }
        )
        self.audit(
            "contract.uploaded",
            actor=actor,
            contract_id=response.contract.id,
            metadata={
                "filename": response.contract.filename,
                "clauses_count": response.clauses_count,
                "use_ai": use_ai,
            },
        )
        return response

    def get_contract(self, contract_id: str) -> ContractRecord:
        return self.store.get_contract(contract_id)

    def list_contracts(self) -> list[ContractRecord]:
        return self.store.list_contracts()

    def list_obligations(
        self,
        contract_ids: list[str] | None = None,
        status: ObligationStatus | None = None,
        category: str | None = None,
    ) -> ObligationListResponse:
        obligations = self.store.list_obligations(contract_ids, status, category)
        return ObligationListResponse(obligations=obligations, total=len(obligations))

    def update_obligation(self, obligation_id: str, updates: dict) -> Obligation:
        obligation = self.store.update_obligation(obligation_id, updates)
        self.audit(
            "obligation.updated",
            contract_id=obligation.contract_id,
            metadata={"obligation_id": obligation_id, **updates},
        )
        return obligation

    def get_due_diligence(self, contract_id: str) -> DueDiligenceResponse:
        self.store.get_contract(contract_id)
        findings = self.store.get_due_diligence(contract_id)
        status = (
            DueDiligenceStatus.MISSING
            if any(item.status == DueDiligenceStatus.MISSING for item in findings)
            else DueDiligenceStatus.REVIEW
            if any(item.status == DueDiligenceStatus.REVIEW for item in findings)
            else DueDiligenceStatus.PASS
        )
        return DueDiligenceResponse(
            contract_id=contract_id,
            findings=findings,
            overall_status=status,
        )

    def export_contract_report(self, contract_id: str, actor: str) -> bytes:
        contract = self.store.get_contract(contract_id)
        findings = self.store.get_due_diligence(contract_id)
        obligations = self.store.list_obligations(contract_ids=[contract_id])
        risks = self.risk_rules.analyze(contract_id, self.store.get_clauses(contract_id))
        content = build_contract_report(contract, findings, obligations, risks)
        self.audit(
            "contract.report.exported",
            actor=actor,
            contract_id=contract_id,
            metadata={
                "finding_count": len(findings),
                "obligation_count": len(obligations),
                "risk_count": len(risks.risks),
            },
        )
        return content

    def review_due_diligence(
        self, contract_id: str, finding_id: str, reviewer_status: str, reviewer_note: str | None
    ) -> DueDiligenceResponse:
        self.store.get_contract(contract_id)
        findings = self.store.get_due_diligence(contract_id)
        updated = False
        for index, finding in enumerate(findings):
            if finding.id == finding_id:
                findings[index] = finding.model_copy(
                    update={"reviewer_status": reviewer_status, "reviewer_note": reviewer_note}
                )
                updated = True
                break
        if not updated:
            raise NotFoundError(f"Due diligence finding '{finding_id}' was not found.")
        self.store.save_due_diligence(contract_id, findings)
        self.audit(
            "due_diligence.reviewed",
            contract_id=contract_id,
            metadata={"finding_id": finding_id, "reviewer_status": reviewer_status},
        )
        return self.get_due_diligence(contract_id)

    async def ask_portfolio(self, request: PortfolioQuestionRequest) -> PortfolioQuestionResponse:
        contracts = self.store.list_contracts()
        contract_map = {item.id: item for item in contracts}
        allowed_ids = set(request.contract_ids) if request.contract_ids else set(contract_map)
        query_terms = {
            token.lower()
            for token in re.findall(r"[a-zA-Z0-9]+", request.question)
            if len(token) > 2
        }
        category_terms = {
            "payment": {"payment", "payments", "pay", "invoice", "fees"},
            "renewal": {"renewal", "renewals", "renew", "expiry", "expiration"},
            "notice": {"notice", "notices", "notify", "notification"},
            "reporting": {"report", "reports", "reporting"},
            "audit": {"audit", "audits", "inspection"},
            "data_protection": {"privacy", "data", "security", "gdpr"},
            "service_level": {"uptime", "availability", "sla"},
            "delivery": {"delivery", "deliver", "milestone"},
        }
        expanded_terms = set(query_terms)
        for category, synonyms in category_terms.items():
            if query_terms.intersection(synonyms):
                expanded_terms.add(category)
                expanded_terms.update(synonyms)
        broad_query = bool(query_terms.intersection({"all", "every"}))
        matches = []
        for item in self.store.list_obligations(contract_ids=list(allowed_ids)):
            searchable = " ".join(
                [
                    item.category.value,
                    item.title,
                    item.description,
                    item.responsible_party or "",
                    item.trigger or "",
                ]
            ).lower()
            overlap = expanded_terms.intersection(re.findall(r"[a-zA-Z0-9]+", searchable))
            if overlap or not query_terms or broad_query:
                matches.append(item)
        matches = matches[: request.top_k]
        clauses_by_contract = {}
        source_items = []
        for item in matches:
            if item.contract_id not in clauses_by_contract:
                clauses_by_contract[item.contract_id] = {
                    clause.id: clause for clause in self.store.get_clauses(item.contract_id)
                }
            clause = clauses_by_contract[item.contract_id].get(item.clause_id or "")
            source_items.append((item, clause))
        if not matches:
            answer = (
                "I could not find matching recorded obligations. Try a party, "
                "obligation type, or date term."
            )
        else:
            grounded_records = []
            for item, _clause in source_items:
                contract = contract_map.get(item.contract_id)
                grounded_records.append(
                    {
                        "contract": contract.filename if contract else item.contract_id,
                        "category": item.category.value,
                        "title": item.title,
                        "description": item.description,
                        "responsible_party": item.responsible_party,
                        "due_date": item.due_date,
                        "recurrence": item.recurrence,
                        "status": item.status.value,
                        "source_page": item.source_page,
                        "evidence": item.source_text,
                    }
                )
            if request.use_llm:
                answer = await self.ai_service.answer_portfolio_question(
                    request.question,
                    grounded_records,
                    llm_provider=request.llm_provider,
                    llm_model=request.llm_model,
                )
            else:
                lines = []
                for record in grounded_records:
                    due_date = (
                        record["due_date"].date().isoformat()
                        if record["due_date"]
                        else "date not specified"
                    )
                    lines.append(
                        f"{record['contract']}: {record['title']} ({record['category']}), "
                        f"responsible party {record['responsible_party'] or 'unspecified'}, "
                        f"{due_date}, status {record['status']}."
                    )
                answer = "Recorded obligations matching your question:\n" + "\n".join(lines)
        sources = []
        from app.schemas.contracts import SourceSnippet

        for item, clause in source_items:
            sources.append(
                SourceSnippet(
                    clause_id=item.clause_id or item.id,
                    title=item.title,
                    clause_type=clause.type if clause else "other",
                    text=item.source_text,
                    page_start=item.source_page,
                    page_end=item.source_page,
                )
            )
        self.audit(
            "portfolio.question_answered",
            metadata={"matched_obligations": len(matches), "use_llm": request.use_llm},
        )
        return PortfolioQuestionResponse(
            question=request.question,
            answer=answer,
            obligations=matches,
            sources=sources,
        )

    def list_clauses(self, contract_id: str) -> ClauseListResponse:
        clauses = self.store.get_clauses(contract_id)
        return ClauseListResponse(contract_id=contract_id, clauses=clauses)

    async def analyze_risks(
        self,
        contract_id: str,
        request: RiskAnalysisRequest,
    ):
        contract = self.store.get_contract(contract_id)
        clauses = self.store.get_clauses(contract_id)
        raw_text = self.store.get_contract_text(contract_id)
        workflow = RiskAnalysisWorkflow(ai_service=self.ai_service, rule_engine=self.risk_rules)
        result = await workflow.run(
            contract_id=contract.id,
            clauses=clauses,
            contract_text=raw_text,
            use_llm=request.use_llm,
            llm_provider=request.llm_provider,
            llm_model=request.llm_model,
        )
        self.store.update_status(contract_id, "analyzed")
        self.audit(
            "contract.risk_analysis.completed",
            contract_id=contract_id,
            metadata={"use_llm": request.use_llm, "risk_count": len(result.risks)},
        )
        return result

    async def compare_clauses(
        self,
        request: ClauseComparisonRequest,
    ) -> ClauseComparisonResponse:
        workflow = ClauseComparisonWorkflow(self.ai_service, self.comparator)
        result = await workflow.run(request)
        self.audit(
            "contract.clause_comparison.completed",
            metadata={"use_llm": request.use_llm, "risk_delta": result.risk_delta.value},
        )
        return result

    async def ask_contract(
        self,
        contract_id: str,
        request: AskContractRequest,
    ) -> AskContractResponse:
        workflow = ContractQuestionWorkflow(
            store=self.store,
            vector_repository=self.vector_repository,
            ai_service=self.ai_service,
        )
        result = await workflow.run(contract_id, request)
        self.audit(
            "contract.question_answered",
            contract_id=contract_id,
            metadata={"use_llm": request.use_llm, "source_count": len(result.sources)},
        )
        return result

    def audit(
        self,
        action: str,
        actor: str = "system",
        contract_id: str | None = None,
        job_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        self.store.save_audit_event(
            AuditEvent(
                action=action,
                actor=actor,
                contract_id=contract_id,
                job_id=job_id,
                metadata=metadata or {},
            )
        )
