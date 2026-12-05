from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import sessionmaker

from app.core.errors import NotFoundError, StorageError
from app.schemas.contracts import (
    AuditEvent,
    Clause,
    ContractMetadata,
    ContractRecord,
    ContractStatus,
    DueDiligenceFinding,
    JobRecord,
    JobStatus,
    JobType,
    Obligation,
    ObligationStatus,
)
from app.storage.database import (
    AuditEventRow,
    Base,
    ClauseRow,
    ContractRow,
    DueDiligenceFindingRow,
    JobRow,
    ObligationRow,
    make_engine,
    make_session_factory,
)


class PostgresContractStore:
    def __init__(self, database_url: str, auto_create: bool = True):
        self.engine = make_engine(database_url)
        if auto_create:
            Base.metadata.create_all(self.engine)
        self.session_factory: sessionmaker = make_session_factory(self.engine)

    def save_contract(self, contract: ContractRecord, clauses: list[Clause], raw_text: str) -> None:
        try:
            with self.session_factory.begin() as session:
                session.merge(
                    ContractRow(
                        id=contract.id,
                        filename=contract.filename,
                        content_type=contract.content_type,
                        sha256=contract.sha256,
                        size_bytes=contract.size_bytes,
                        page_count=contract.page_count,
                        status=contract.status.value,
                        raw_text=raw_text,
                        metadata_json=contract.metadata.model_dump(mode="json"),
                        created_at=contract.created_at,
                    )
                )
                session.query(ClauseRow).filter_by(contract_id=contract.id).delete()
                session.add_all([self._clause_to_row(clause) for clause in clauses])
        except Exception as exc:
            raise StorageError("Unable to save contract metadata in PostgreSQL.") from exc

    def get_contract(self, contract_id: str) -> ContractRecord:
        row = self._get_contract_row(contract_id)
        return ContractRecord(
            id=row.id,
            filename=row.filename,
            content_type=row.content_type,
            sha256=row.sha256,
            size_bytes=row.size_bytes,
            page_count=row.page_count,
            created_at=row.created_at,
            status=ContractStatus(row.status),
            metadata=ContractMetadata.model_validate(row.metadata_json or {}),
        )

    def list_contracts(self) -> list[ContractRecord]:
        with self.session_factory() as session:
            rows = session.query(ContractRow).order_by(ContractRow.created_at.desc()).all()
            return [
                ContractRecord(
                    id=row.id,
                    filename=row.filename,
                    content_type=row.content_type,
                    sha256=row.sha256,
                    size_bytes=row.size_bytes,
                    page_count=row.page_count,
                    created_at=row.created_at,
                    status=ContractStatus(row.status),
                    metadata=ContractMetadata.model_validate(row.metadata_json or {}),
                )
                for row in rows
            ]

    def get_clauses(self, contract_id: str) -> list[Clause]:
        with self.session_factory() as session:
            rows = (
                session.query(ClauseRow)
                .filter_by(contract_id=contract_id)
                .order_by(ClauseRow.start_char)
                .all()
            )
        if not rows:
            self._get_contract_row(contract_id)
        return [self._row_to_clause(row) for row in rows]

    def get_contract_text(self, contract_id: str) -> str:
        return self._get_contract_row(contract_id).raw_text

    def update_status(self, contract_id: str, status: str) -> None:
        with self.session_factory.begin() as session:
            row = session.get(ContractRow, contract_id)
            if row is None:
                raise NotFoundError(f"Contract '{contract_id}' was not found.")
            row.status = ContractStatus(status).value

    def save_obligations(self, contract_id: str, obligations: list[Obligation]) -> None:
        with self.session_factory.begin() as session:
            session.query(ObligationRow).filter_by(contract_id=contract_id).delete()
            session.add_all([self._obligation_to_row(item) for item in obligations])

    def list_obligations(
        self,
        contract_ids: list[str] | None = None,
        status: ObligationStatus | None = None,
        category: str | None = None,
    ) -> list[Obligation]:
        with self.session_factory() as session:
            query = session.query(ObligationRow)
            if contract_ids:
                query = query.filter(ObligationRow.contract_id.in_(contract_ids))
            if status:
                query = query.filter_by(status=status.value)
            if category:
                query = query.filter_by(category=category)
            rows = query.order_by(ObligationRow.due_date, ObligationRow.created_at).all()
            return [self._row_to_obligation(row) for row in rows]

    def update_obligation(self, obligation_id: str, updates: dict[str, Any]) -> Obligation:
        with self.session_factory.begin() as session:
            row = session.get(ObligationRow, obligation_id)
            if row is None:
                raise NotFoundError(f"Obligation '{obligation_id}' was not found.")
            allowed = {"status", "owner", "review_note", "due_date"}
            for key, value in updates.items():
                if key in allowed:
                    setattr(row, key, value.value if isinstance(value, ObligationStatus) else value)
            row.updated_at = datetime.now(UTC)
            return self._row_to_obligation(row)

    def save_due_diligence(
        self, contract_id: str, findings: list[DueDiligenceFinding]
    ) -> None:
        with self.session_factory.begin() as session:
            session.query(DueDiligenceFindingRow).filter_by(contract_id=contract_id).delete()
            session.add_all([self._finding_to_row(item) for item in findings])

    def get_due_diligence(self, contract_id: str) -> list[DueDiligenceFinding]:
        with self.session_factory() as session:
            rows = (
                session.query(DueDiligenceFindingRow)
                .filter_by(contract_id=contract_id)
                .order_by(DueDiligenceFindingRow.created_at)
                .all()
            )
            return [self._row_to_finding(row) for row in rows]

    def save_job(self, job: JobRecord) -> None:
        try:
            with self.session_factory.begin() as session:
                session.merge(self._job_to_row(job))
        except Exception as exc:
            raise StorageError("Unable to save job metadata in PostgreSQL.") from exc

    def get_job(self, job_id: str) -> JobRecord:
        row = self._get_job_row(job_id)
        return self._row_to_job(row)

    def update_job(
        self,
        job_id: str,
        status: JobStatus,
        contract_id: str | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> JobRecord:
        with self.session_factory.begin() as session:
            row = session.get(JobRow, job_id)
            if row is None:
                raise NotFoundError(f"Job '{job_id}' was not found.")
            row.status = status.value
            row.updated_at = datetime.now(UTC)
            if contract_id is not None:
                row.contract_id = contract_id
            if result is not None:
                row.result_json = result
            if error is not None:
                row.error = error
            job = self._row_to_job(row)
        return job

    def save_audit_event(self, event: AuditEvent) -> None:
        try:
            with self.session_factory.begin() as session:
                session.merge(
                    AuditEventRow(
                        id=event.id,
                        action=event.action,
                        actor=event.actor,
                        contract_id=event.contract_id,
                        job_id=event.job_id,
                        metadata_json=event.metadata,
                        created_at=event.created_at,
                    )
                )
        except Exception as exc:
            raise StorageError("Unable to save audit event in PostgreSQL.") from exc

    def _get_contract_row(self, contract_id: str) -> ContractRow:
        with self.session_factory() as session:
            row = session.get(ContractRow, contract_id)
            if row is None:
                raise NotFoundError(f"Contract '{contract_id}' was not found.")
            session.expunge(row)
            return row

    def _get_job_row(self, job_id: str) -> JobRow:
        with self.session_factory() as session:
            row = session.get(JobRow, job_id)
            if row is None:
                raise NotFoundError(f"Job '{job_id}' was not found.")
            session.expunge(row)
            return row

    def _clause_to_row(self, clause: Clause) -> ClauseRow:
        return ClauseRow(
            id=clause.id,
            contract_id=clause.contract_id,
            type=clause.type.value,
            title=clause.title,
            text=clause.text,
            page_start=clause.page_start,
            page_end=clause.page_end,
            start_char=clause.start_char,
            end_char=clause.end_char,
            confidence=clause.confidence,
            source=clause.source,
        )

    def _row_to_clause(self, row: ClauseRow) -> Clause:
        return Clause(
            id=row.id,
            contract_id=row.contract_id,
            type=row.type,
            title=row.title,
            text=row.text,
            page_start=row.page_start,
            page_end=row.page_end,
            start_char=row.start_char,
            end_char=row.end_char,
            confidence=row.confidence,
            source=row.source,
        )

    def _job_to_row(self, job: JobRecord) -> JobRow:
        return JobRow(
            id=job.id,
            type=job.type.value,
            status=job.status.value,
            contract_id=job.contract_id,
            error=job.error,
            result_json=job.result,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    def _obligation_to_row(self, obligation: Obligation) -> ObligationRow:
        return ObligationRow(
            id=obligation.id,
            contract_id=obligation.contract_id,
            clause_id=obligation.clause_id,
            category=obligation.category.value,
            title=obligation.title,
            description=obligation.description,
            responsible_party=obligation.responsible_party,
            counterparty=obligation.counterparty,
            trigger=obligation.trigger,
            due_date=obligation.due_date,
            recurrence=obligation.recurrence,
            owner=obligation.owner,
            status=obligation.status.value,
            source_page=obligation.source_page,
            source_text=obligation.source_text,
            confidence=obligation.confidence,
            review_note=obligation.review_note,
            created_at=obligation.created_at,
            updated_at=obligation.updated_at,
        )

    def _row_to_obligation(self, row: ObligationRow) -> Obligation:
        return Obligation(
            id=row.id,
            contract_id=row.contract_id,
            clause_id=row.clause_id,
            category=row.category,
            title=row.title,
            description=row.description,
            responsible_party=row.responsible_party,
            counterparty=row.counterparty,
            trigger=row.trigger,
            due_date=row.due_date,
            recurrence=row.recurrence,
            owner=row.owner,
            status=row.status,
            source_page=row.source_page,
            source_text=row.source_text,
            confidence=row.confidence,
            review_note=row.review_note,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _finding_to_row(self, finding: DueDiligenceFinding) -> DueDiligenceFindingRow:
        return DueDiligenceFindingRow(
            id=finding.id,
            contract_id=finding.contract_id,
            checklist_item=finding.checklist_item,
            status=finding.status.value,
            severity=finding.severity.value,
            explanation=finding.explanation,
            recommendation=finding.recommendation,
            clause_id=finding.clause_id,
            source_page=finding.source_page,
            evidence=finding.evidence,
            reviewer_status=finding.reviewer_status,
            reviewer_note=finding.reviewer_note,
            created_at=finding.created_at,
        )

    def _row_to_finding(self, row: DueDiligenceFindingRow) -> DueDiligenceFinding:
        return DueDiligenceFinding(
            id=row.id,
            contract_id=row.contract_id,
            checklist_item=row.checklist_item,
            status=row.status,
            severity=row.severity,
            explanation=row.explanation,
            recommendation=row.recommendation,
            clause_id=row.clause_id,
            source_page=row.source_page,
            evidence=row.evidence,
            reviewer_status=row.reviewer_status,
            reviewer_note=row.reviewer_note,
            created_at=row.created_at,
        )

    def _row_to_job(self, row: JobRow) -> JobRecord:
        return JobRecord(
            id=row.id,
            type=JobType(row.type),
            status=JobStatus(row.status),
            contract_id=row.contract_id,
            error=row.error,
            result=row.result_json or {},
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
