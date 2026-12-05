export type Contract = {
  id: string;
  filename: string;
  page_count: number;
  created_at: string;
  status: string;
  metadata: Record<string, string | null>;
};

export type Obligation = {
  id: string;
  contract_id: string;
  category: string;
  title: string;
  description: string;
  responsible_party: string | null;
  due_date: string | null;
  recurrence: string | null;
  owner: string | null;
  status: string;
  confidence: number;
  source_page: number | null;
  source_text: string;
  review_note: string | null;
};

export type Finding = {
  id: string;
  checklist_item: string;
  status: string;
  severity: string;
  explanation: string;
  recommendation: string;
  source_page: number | null;
  evidence: string | null;
  reviewer_status: string;
  reviewer_note: string | null;
};

export type Source = {
  title: string;
  text: string;
  page_start: number | null;
  page_end: number | null;
};

export class Api {
  constructor(readonly base: string, readonly token: string) {}

  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (this.token) headers.set("Authorization", `Bearer ${this.token}`);
    if (init.body && !(init.body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
    }
    let response: Response;
    try {
      response = await fetch(`${this.base.replace(/\/$/, "")}${path}`, { ...init, headers });
    } catch {
      throw new Error(`Cannot reach API at ${this.base}. Check the API URL and forwarded port.`);
    }
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.detail ?? payload.message ?? `API request failed (${response.status}).`);
    }
    return payload as T;
  }

  contracts() {
    return this.request<Contract[]>("/contracts");
  }

  obligations() {
    return this.request<{ obligations: Obligation[]; total: number }>("/obligations");
  }

  diligence(contractId: string) {
    return this.request<{ findings: Finding[]; overall_status: string }>(
      `/contracts/${encodeURIComponent(contractId)}/due-diligence`,
    );
  }

  async contractReport(contractId: string): Promise<Blob> {
    const headers = new Headers();
    if (this.token) headers.set("Authorization", `Bearer ${this.token}`);
    let response: Response;
    try {
      response = await fetch(
        `${this.base.replace(/\/$/, "")}/contracts/${encodeURIComponent(contractId)}/report`,
        { headers },
      );
    } catch {
      throw new Error(`Cannot reach API at ${this.base}. Check the API URL and forwarded port.`);
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail ?? `Report download failed (${response.status}).`);
    }
    return response.blob();
  }

  async upload(file: File, useAi: boolean, provider: string) {
    const form = new FormData();
    form.set("file", file);
    return this.request<{ job: { id: string; status: string; contract_id?: string } }>(
      `/contracts/upload-async?use_ai=${useAi}&llm_provider=${provider}`,
      { method: "POST", body: form },
    );
  }

  job(id: string) {
    return this.request<{ job: { id: string; status: string; contract_id?: string; error?: string } }>(
      `/jobs/${encodeURIComponent(id)}`,
    );
  }

  ask(question: string, contractIds: string[], useLlm: boolean, provider: string) {
    return this.request<{ answer: string; obligations: Obligation[]; sources: Source[] }>(
      "/portfolio/ask",
      {
        method: "POST",
        body: JSON.stringify({ question, contract_ids: contractIds, use_llm: useLlm, llm_provider: provider }),
      },
    );
  }

  reviewFinding(contractId: string, findingId: string, reviewerStatus: string, reviewerNote: string) {
    return this.request(`/contracts/${encodeURIComponent(contractId)}/due-diligence/${encodeURIComponent(findingId)}`, {
      method: "PATCH",
      body: JSON.stringify({ reviewer_status: reviewerStatus, reviewer_note: reviewerNote || null }),
    });
  }

  updateObligation(id: string, updates: Partial<Pick<Obligation, "owner" | "status" | "review_note">>) {
    return this.request(`/obligations/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    });
  }

  risks(contractId: string, useLlm: boolean, provider: string) {
    return this.request<Record<string, unknown>>(`/contracts/${encodeURIComponent(contractId)}/risks`, {
      method: "POST",
      body: JSON.stringify({ use_llm: useLlm, llm_provider: provider }),
    });
  }

  clauses(contractId: string) {
    return this.request<{ clauses: Array<{ id: string; title: string; type: string; text: string; page_start: number | null }> }>(
      `/contracts/${encodeURIComponent(contractId)}/clauses`,
    );
  }

  compare(source: string, counterparty: string, preferred: string, useLlm: boolean, provider: string) {
    return this.request<Record<string, unknown>>("/compare", {
      method: "POST",
      body: JSON.stringify({
        source_clause: { title: "Current position", text: source },
        counterparty_clause: { title: "Counterparty position", text: counterparty },
        preferred_position: preferred || null,
        use_llm: useLlm,
        llm_provider: provider,
      }),
    });
  }
}
