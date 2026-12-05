import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity, ArrowRightLeft, BookOpenCheck, BriefcaseBusiness, Check, ChevronDown,
  CircleAlert, FileCheck2, FileDown, FileUp, LayoutDashboard, LoaderCircle, LockKeyhole,
  MessageSquareText, RefreshCw, Scale, Search, Settings2, ShieldCheck, Sparkles,
} from "lucide-react";
import { Api, type Contract, type Finding, type Obligation, type Source } from "./api";

type View = "overview" | "upload" | "diligence" | "obligations" | "portfolio" | "contract-qa" | "risks" | "compare";
const providers = [
  ["ollama", "Ollama (local)"], ["openai", "OpenAI"], ["anthropic", "Anthropic Claude"],
  ["google", "Google Gemini"], ["azure_openai", "Azure OpenAI"], ["groq", "Groq"],
  ["mistral", "Mistral AI"], ["cohere", "Cohere"], ["bedrock", "Amazon Bedrock"],
  ["deepseek", "DeepSeek"], ["xai", "xAI Grok"], ["openrouter", "OpenRouter"],
] as const;
const views: Array<{ id: View; label: string; icon: typeof LayoutDashboard }> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "upload", label: "Upload contract", icon: FileUp },
  { id: "diligence", label: "Due diligence", icon: ShieldCheck },
  { id: "obligations", label: "Obligations", icon: BookOpenCheck },
  { id: "portfolio", label: "Portfolio Q&A", icon: MessageSquareText },
  { id: "contract-qa", label: "Contract Q&A", icon: Search },
  { id: "risks", label: "Risk analysis", icon: Scale },
  { id: "compare", label: "Clause comparison", icon: ArrowRightLeft },
];

export default function App() {
  const [base, setBase] = useState(import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000");
  const [token, setToken] = useState("");
  const [api, setApi] = useState<Api | null>(null);
  const [view, setView] = useState<View>("overview");
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [obligations, setObligations] = useState<Obligation[]>([]);
  const [selectedContract, setSelectedContract] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [provider, setProvider] = useState("ollama");
  const [useLlm, setUseLlm] = useState(false);
  const [connected, setConnected] = useState(false);

  const refresh = async (client = api) => {
    if (!client) return;
    setError("");
    try {
      const [contractData, obligationData] = await Promise.all([client.contracts(), client.obligations()]);
      setContracts(contractData);
      setObligations(obligationData.obligations);
      setSelectedContract((current) => current || contractData[0]?.id || "");
      setConnected(true);
    } catch (cause) {
      setConnected(false);
      setError(cause instanceof Error ? cause.message : "Unable to load workspace data.");
    }
  };

  useEffect(() => { if (api) void refresh(api); }, [api]);
  const contractNames = useMemo(() => new Map(contracts.map((item) => [item.id, item.filename] as const)), [contracts]);
  const openObligations = obligations.filter((item) => item.status === "open" || item.status === "in_progress").length;

  const connect = (event: React.FormEvent) => {
    event.preventDefault();
    setMessage("");
    setApi(new Api(base.trim().replace(/\/$/, ""), token.trim()));
  };

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    setMessage("");
    try { await work(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "The request failed."); }
    finally { setBusy(false); }
  };

  const upload = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!api) return;
    const form = new FormData(event.currentTarget);
    const file = form.get("pdf");
    if (!(file instanceof File) || !file.name) return setError("Choose a PDF first.");
    await run(async () => {
      const accepted = await api.upload(file, useLlm, provider);
      setMessage(`Ingestion job ${accepted.job.id} queued.`);
      for (let attempt = 0; attempt < 120; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 1500));
        const status = await api.job(accepted.job.id);
        if (status.job.status === "failed") throw new Error(status.job.error || "Contract processing failed.");
        if (status.job.status === "succeeded") {
          setMessage(`Contract processed${status.job.contract_id ? `: ${status.job.contract_id}` : ""}.`);
          await refresh(api);
          return;
        }
      }
      setMessage(`Job ${accepted.job.id} is still running. Refresh the workspace in a moment.`);
    });
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" onClick={() => setView("overview")}>
          <span className="brand-mark"><BriefcaseBusiness size={20} /></span>
          <span><strong>Contract AI Assistant</strong><small>Contract intelligence</small></span>
        </a>
        <div className="nav-label">Workspace</div>
        <nav aria-label="Workspace">
          {views.map(({ id, label, icon: Icon }) => (
            <button className={`nav-item ${view === id ? "active" : ""}`} key={id} onClick={() => setView(id)}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
              {id === "obligations" && openObligations > 0 && <span className="nav-count">{openObligations}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className={`connection-dot ${connected ? "online" : ""}`} />
          <span>{connected ? "API connected" : "API not connected"}</span>
          <button className="icon-button" title="Configure API connection" onClick={() => document.getElementById("connection")?.scrollIntoView({ behavior: "smooth" })}><Settings2 size={16} /></button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="breadcrumbs">Workspace <span>/</span> {views.find((item) => item.id === view)?.label}</div>
          <div className="top-actions">
            <label className="provider-label">AI provider
              <select value={provider} onChange={(event) => setProvider(event.target.value)}>
                {providers.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
            <label className="toggle-label"><input type="checkbox" checked={useLlm} onChange={(event) => setUseLlm(event.target.checked)} /> AI analysis</label>
            <button className="icon-button" title="Refresh workspace" onClick={() => void refresh()} disabled={!api || busy}><RefreshCw size={16} /></button>
          </div>
        </header>

        <div className="content">
          <div className="page-heading">
            <div><div className="eyebrow">LEGAL OPERATIONS</div><h1>{views.find((item) => item.id === view)?.label}</h1></div>
            {view === "overview" && <button className="button primary" onClick={() => setView("upload")}><FileUp size={16} /> Add contract</button>}
          </div>
          {error && <div className="notice error"><CircleAlert size={18} />{error}</div>}
          {message && <div className="notice success"><Check size={18} />{message}</div>}
          {!api && <ConnectionCard base={base} token={token} setBase={setBase} setToken={setToken} connect={connect} />}
          {api && <>
            {view === "overview" && <Overview contracts={contracts} obligations={obligations} setView={setView} setSelectedContract={setSelectedContract} />}
            {view === "upload" && <UploadPage upload={upload} useLlm={useLlm} setUseLlm={setUseLlm} provider={provider} busy={busy} />}
            {view === "obligations" && <ObligationsPage api={api} obligations={obligations} contractNames={contractNames} onSaved={() => refresh()} run={run} />}
            {view === "diligence" && <DiligencePage api={api} contracts={contracts} selected={selectedContract} setSelected={setSelectedContract} run={run} />}
            {view === "portfolio" && <PortfolioPage api={api} contracts={contracts} run={run} provider={provider} useLlm={useLlm} />}
            {view === "contract-qa" && <ContractQaPage api={api} contracts={contracts} selected={selectedContract} setSelected={setSelectedContract} run={run} provider={provider} useLlm={useLlm} />}
            {view === "risks" && <RisksPage api={api} contracts={contracts} selected={selectedContract} setSelected={setSelectedContract} run={run} provider={provider} useLlm={useLlm} />}
            {view === "compare" && <ComparePage api={api} run={run} provider={provider} useLlm={useLlm} />}
          </>}
          <ConnectionSettings base={base} token={token} setBase={setBase} setToken={setToken} connect={connect} api={api} />
          <footer>Contract analysis is decision support. Confirm findings against the source document and obtain qualified legal review.</footer>
        </div>
      </main>
      {busy && <div className="busy-indicator"><LoaderCircle className="spin" size={17} /> Working</div>}
    </div>
  );
}

function ConnectionCard({ base, token, setBase, setToken, connect }: { base: string; token: string; setBase: (v: string) => void; setToken: (v: string) => void; connect: (event: FormEvent) => void }) {
  return <section className="connection-card"><div className="connection-icon"><LockKeyhole size={20} /></div><h2>Connect to your API</h2><p>Set the FastAPI address and, when authentication is enabled, your bearer token. The token stays in this browser tab and is not saved.</p><form onSubmit={connect} className="connection-form"><label>API base URL<input value={base} onChange={(event) => setBase(event.target.value)} placeholder="https://your-api.example.com" required /></label><label>API bearer token<input type="password" value={token} onChange={(event) => setToken(event.target.value)} autoComplete="off" placeholder="Required only when API auth is enabled" /></label><button className="button primary" type="submit">Connect <ArrowRightLeft size={16} /></button></form></section>;
}

function ConnectionSettings({ base, token, setBase, setToken, connect, api }: { base: string; token: string; setBase: (v: string) => void; setToken: (v: string) => void; connect: (event: FormEvent) => void; api: Api | null }) {
  return <details className="settings" id="connection"><summary><Settings2 size={16} /> API connection <ChevronDown size={15} /></summary><form onSubmit={connect} className="settings-form"><label>API base URL<input value={base} onChange={(event) => setBase(event.target.value)} required /></label><label>Bearer token<input type="password" value={token} onChange={(event) => setToken(event.target.value)} autoComplete="off" /></label><button className="button secondary" type="submit">{api ? "Reconnect" : "Connect"}</button></form><small>Credentials are held in memory only and cleared when this page is reloaded.</small></details>;
}

function Overview({ contracts, obligations, setView, setSelectedContract }: { contracts: Contract[]; obligations: Obligation[]; setView: (view: View) => void; setSelectedContract: (id: string) => void }) {
  const diligenceCount = obligations.filter((item) => item.status === "open").length;
  return <>
    <div className="metric-grid"><Metric label="Contracts" value={contracts.length} icon={<FileCheck2 />} /><Metric label="Open obligations" value={diligenceCount} icon={<Activity />} /><Metric label="Renewal obligations" value={obligations.filter((item) => item.category === "renewal").length} icon={<RefreshCw />} /><Metric label="Unassigned obligations" value={obligations.filter((item) => !item.owner).length} icon={<CircleAlert />} /></div>
    <section className="section"><div className="section-heading"><div><h2>Contracts</h2><p>Recent contracts in your workspace</p></div><button className="text-button" onClick={() => setView("obligations")}>View obligations <ArrowRightLeft size={15} /></button></div>
      {contracts.length ? <div className="table-wrap"><table><thead><tr><th>Contract</th><th>Type</th><th>Pages</th><th>Uploaded</th><th>Status</th><th></th></tr></thead><tbody>{contracts.map((item) => <tr key={item.id}><td><button className="contract-link" onClick={() => { setSelectedContract(item.id); setView("contract-qa"); }}><FileCheck2 size={17} /><span>{item.filename}<small>{item.id}</small></span></button></td><td>{item.metadata?.contract_type || "Unclassified"}</td><td>{item.page_count}</td><td>{new Date(item.created_at).toLocaleDateString()}</td><td><Status value={item.status} /></td><td><button className="icon-button" title="Review due diligence" onClick={() => { setSelectedContract(item.id); setView("diligence"); }}><ShieldCheck size={16} /></button></td></tr>)}</tbody></table></div> : <Empty icon={<FileUp />} title="No contracts yet" text="Upload a PDF to start clause extraction and review." action={() => setView("upload")} actionLabel="Upload a contract" />}
    </section>
    <section className="section"><div className="section-heading"><div><h2>Upcoming obligations</h2><p>Tracked across all contracts</p></div><button className="text-button" onClick={() => setView("obligations")}>Open register <ArrowRightLeft size={15} /></button></div><ObligationTable obligations={obligations.slice(0, 5)} contracts={new Map(contracts.map((item) => [item.id, item.filename]))} /></section>
  </>;
}

function Metric({ label, value, icon }: { label: string; value: number; icon: ReactNode }) { return <div className="metric"><span className="metric-icon">{icon}</span><div><span>{label}</span><strong>{value}</strong></div></div>; }
function Status({ value }: { value: string }) { return <span className={`status status-${value.replaceAll("_", "-")}`}>{value.replaceAll("_", " ")}</span>; }
function Empty({ icon, title, text, action, actionLabel }: { icon: ReactNode; title: string; text: string; action?: () => void; actionLabel?: string }) { return <div className="empty"><span>{icon}</span><strong>{title}</strong><p>{text}</p>{action && <button className="button secondary" onClick={action}>{actionLabel}</button>}</div>; }

function ObligationTable({ obligations, contracts }: { obligations: Obligation[]; contracts: Map<string, string> }) {
  if (!obligations.length) return <Empty icon={<BookOpenCheck />} title="No obligations recorded" text="Upload a contract to extract obligations." />;
  return <div className="table-wrap"><table><thead><tr><th>Obligation</th><th>Contract</th><th>Responsible party</th><th>Due</th><th>Status</th></tr></thead><tbody>{obligations.map((item) => <tr key={item.id}><td><strong>{item.title}</strong><small className="table-sub">{item.category.replaceAll("_", " ")}</small></td><td>{contracts.get(item.contract_id) || item.contract_id}</td><td>{item.responsible_party || "Unspecified"}</td><td>{item.due_date ? new Date(item.due_date).toLocaleDateString() : "Not specified"}</td><td><Status value={item.status} /></td></tr>)}</tbody></table></div>;
}

function UploadPage({ upload, useLlm, setUseLlm, provider, busy }: { upload: (event: React.FormEvent<HTMLFormElement>) => void; useLlm: boolean; setUseLlm: (v: boolean) => void; provider: string; busy: boolean }) { const label = providers.find(([id]) => id === provider)?.[1] ?? provider; return <section className="form-panel"><h2>Ingest a contract</h2><p>Upload a PDF to extract clauses, obligations, and due-diligence evidence.</p><form onSubmit={upload} className="stack-form"><label>PDF contract<input type="file" name="pdf" accept="application/pdf,.pdf" required /></label><label className="check-line"><input type="checkbox" checked={useLlm} onChange={(event) => setUseLlm(event.target.checked)} /> Refine extracted clauses using {label}</label><button className="button primary" disabled={busy}><FileUp size={16} /> Upload and process</button></form></section>; }

function ObligationsPage({ api, obligations, contractNames, onSaved, run }: { api: Api; obligations: Obligation[]; contractNames: Map<string, string>; onSaved: () => void; run: (work: () => Promise<void>) => void }) {
  const [category, setCategory] = useState("all"); const [status, setStatus] = useState("all"); const [query, setQuery] = useState("");
  const filtered = obligations.filter((item) => (category === "all" || item.category === category) && (status === "all" || item.status === status) && `${item.title} ${item.description} ${item.responsible_party ?? ""}`.toLowerCase().includes(query.toLowerCase()));
  const item = filtered[0];
  const [owner, setOwner] = useState(""); const [note, setNote] = useState(""); const [nextStatus, setNextStatus] = useState("open");
  useEffect(() => { if (item) { setOwner(item.owner ?? ""); setNote(item.review_note ?? ""); setNextStatus(item.status); } }, [item?.id]);
  return <><div className="filter-bar"><label><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search obligations or parties" /></label><select value={category} onChange={(event) => setCategory(event.target.value)}><option value="all">All categories</option>{[...new Set(obligations.map((x) => x.category))].sort().map((x) => <option key={x} value={x}>{x.replaceAll("_", " ")}</option>)}</select><select value={status} onChange={(event) => setStatus(event.target.value)}><option value="all">All statuses</option>{["open", "in_progress", "completed", "waived"].map((x) => <option key={x} value={x}>{x.replaceAll("_", " ")}</option>)}</select><span className="muted">{filtered.length} records</span></div><section className="section"><ObligationTable obligations={filtered} contracts={contractNames} /></section>{item && <section className="detail-panel"><div className="section-heading"><div><div className="eyebrow">SOURCE RECORD</div><h2>{item.title}</h2><p>{contractNames.get(item.contract_id) ?? item.contract_id} · page {item.source_page ?? "not identified"}</p></div><Status value={item.status} /></div><p>{item.description}</p><blockquote>{item.source_text}</blockquote><div className="inline-form"><label>Owner<input value={owner} onChange={(event) => setOwner(event.target.value)} /></label><label>Status<select value={nextStatus} onChange={(event) => setNextStatus(event.target.value)}>{["open", "in_progress", "completed", "waived"].map((x) => <option key={x} value={x}>{x.replaceAll("_", " ")}</option>)}</select></label><label>Review note<input value={note} onChange={(event) => setNote(event.target.value)} /></label><button className="button secondary" onClick={() => run(async () => { await api.updateObligation(item.id, { owner: owner || null, status: nextStatus, review_note: note || null }); onSaved(); })}>Save changes</button></div></section>}</>;
}

function DiligencePage({ api, contracts, selected, setSelected, run }: { api: Api; contracts: Contract[]; selected: string; setSelected: (id: string) => void; run: (work: () => Promise<unknown>) => void }) {
  const [findings, setFindings] = useState<Finding[]>([]); const [overall, setOverall] = useState(""); const [notes, setNotes] = useState<Record<string, string>>({}); const [loadError, setLoadError] = useState("");
  useEffect(() => {
    if (!selected) return;
    let active = true;
    void api.diligence(selected).then((data) => {
      if (active) { setFindings(data.findings); setOverall(data.overall_status); setLoadError(""); }
    }).catch((cause: unknown) => {
      if (active) setLoadError(cause instanceof Error ? cause.message : "Could not load due-diligence findings.");
    });
    return () => { active = false; };
  }, [api, selected]);
  if (!contracts.length) return <Empty icon={<ShieldCheck />} title="No contracts available" text="Upload a contract to generate a due-diligence checklist." />;
  const downloadReport = () => run(async () => {
    const blob = await api.contractReport(selected);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `contract-review-${selected}.pdf`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  return <><div className="toolbar"><label>Contract<select value={selected} onChange={(event) => setSelected(event.target.value)}>{contracts.map((item) => <option key={item.id} value={item.id}>{item.filename}</option>)}</select></label><span>Overall: <Status value={overall || "review"} /></span><button className="button secondary" disabled={!selected} onClick={downloadReport}><FileDown size={16} /> Export PDF</button></div>{loadError && <div className="notice error"><CircleAlert size={18} />{loadError}</div>}<div className="finding-list">{findings.map((finding) => <FindingRow key={finding.id} api={api} contractId={selected} finding={finding} note={notes[finding.id] ?? finding.reviewer_note ?? ""} setNote={(value) => setNotes((prev) => ({ ...prev, [finding.id]: value }))} run={run} />)}</div></>;
}

function FindingRow({ api, contractId, finding, note, setNote, run }: { api: Api; contractId: string; finding: Finding; note: string; setNote: (value: string) => void; run: (work: () => Promise<unknown>) => void }) { const [decision, setDecision] = useState(finding.reviewer_status); return <article className="finding"><div className="finding-title"><div><span className={`severity severity-${finding.severity}`}>{finding.severity}</span><h3>{finding.checklist_item}</h3></div><Status value={finding.status} /></div><p>{finding.explanation}</p><div className="recommendation"><strong>Recommended action</strong><p>{finding.recommendation}</p></div>{finding.evidence && <details><summary>Evidence · page {finding.source_page ?? "unknown"}</summary><blockquote>{finding.evidence}</blockquote></details>}<div className="inline-form review-form"><label>Reviewer disposition<select value={decision} onChange={(event) => setDecision(event.target.value)}>{["pending", "confirmed", "dismissed", "needs_follow_up"].map((x) => <option key={x} value={x}>{x.replaceAll("_", " ")}</option>)}</select></label><label>Review note<input value={note} onChange={(event) => setNote(event.target.value)} /></label><button className="button secondary" disabled={decision === "pending"} onClick={() => run(() => api.reviewFinding(contractId, finding.id, decision, note))}>Save review</button></div></article>; }

function PortfolioPage({ api, contracts, run, provider, useLlm }: { api: Api; contracts: Contract[]; run: (work: () => Promise<void>) => void; provider: string; useLlm: boolean }) { const [question, setQuestion] = useState(""); const [selected, setSelected] = useState<string[]>([]); const [answer, setAnswer] = useState(""); const [sources, setSources] = useState<Source[]>([]); return <section className="form-panel"><h2>Ask across your contract portfolio</h2><p>Answers are grounded in extracted obligation records and return source text for review.</p><label>Contracts <select multiple value={selected} onChange={(event) => setSelected(Array.from(event.target.selectedOptions, (option) => option.value))}>{contracts.map((item) => <option key={item.id} value={item.id}>{item.filename}</option>)}</select><small>Leave empty to search all contracts. Use Ctrl/Cmd to select multiple.</small></label><label>Question<textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Which suppliers have annual renewal obligations?" rows={3} /></label><button className="button primary" disabled={question.trim().length < 3} onClick={() => run(async () => { const result = await api.ask(question, selected, useLlm, provider); setAnswer(result.answer); setSources(result.sources); })}><MessageSquareText size={16} /> Ask portfolio</button>{answer && <Answer answer={answer} sources={sources} />}</section>; }

function Answer({ answer, sources }: { answer: string; sources: Source[] }) { return <div className="answer"><div className="answer-heading"><Sparkles size={17} /><strong>Response</strong></div><p>{answer}</p>{sources.map((source, index) => <details key={`${source.title}-${index}`}><summary>{source.title} · page {source.page_start ?? "unknown"}</summary><blockquote>{source.text}</blockquote></details>)}</div>; }

function ContractQaPage({ api, contracts, selected, setSelected, run, provider, useLlm }: { api: Api; contracts: Contract[]; selected: string; setSelected: (id: string) => void; run: (work: () => Promise<void>) => void; provider: string; useLlm: boolean }) { const [question, setQuestion] = useState(""); const [answer, setAnswer] = useState(""); const [sources, setSources] = useState<Source[]>([]); return <section className="form-panel"><h2>Ask a contract</h2><ContractSelect contracts={contracts} selected={selected} setSelected={setSelected} /><label>Question<textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} placeholder="What is the termination notice period?" /></label><button className="button primary" disabled={!selected || question.trim().length < 3} onClick={() => run(async () => { const data = await api.request<{ answer: string; sources: Source[] }>(`/contracts/${encodeURIComponent(selected)}/ask`, { method: "POST", body: JSON.stringify({ question, use_llm: useLlm, llm_provider: provider }) }); setAnswer(data.answer); setSources(data.sources); })}><MessageSquareText size={16} /> Ask contract</button>{answer && <Answer answer={answer} sources={sources} />}</section>; }

function ContractSelect({ contracts, selected, setSelected }: { contracts: Contract[]; selected: string; setSelected: (id: string) => void }) { return <label>Contract<select value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Select a contract</option>{contracts.map((item) => <option key={item.id} value={item.id}>{item.filename}</option>)}</select></label>; }

function RisksPage({ api, contracts, selected, setSelected, run, provider, useLlm }: { api: Api; contracts: Contract[]; selected: string; setSelected: (id: string) => void; run: (work: () => Promise<void>) => void; provider: string; useLlm: boolean }) { const [result, setResult] = useState<Record<string, unknown> | null>(null); return <section className="form-panel"><h2>Analyze contract risks</h2><ContractSelect contracts={contracts} selected={selected} setSelected={setSelected} /><button className="button primary" disabled={!selected} onClick={() => run(async () => setResult(await api.risks(selected, useLlm, provider)))}><Scale size={16} /> Analyze risks</button>{result && <div className="result-json"><pre>{JSON.stringify(result, null, 2)}</pre></div>}</section>; }

function ComparePage({ api, run, provider, useLlm }: { api: Api; run: (work: () => Promise<void>) => void; provider: string; useLlm: boolean }) { const [source, setSource] = useState(""); const [counterparty, setCounterparty] = useState(""); const [preferred, setPreferred] = useState(""); const [result, setResult] = useState<Record<string, unknown> | null>(null); return <section className="form-panel"><h2>Compare clause positions</h2><div className="two-fields"><label>Current position<textarea value={source} onChange={(event) => setSource(event.target.value)} rows={7} /></label><label>Counterparty position<textarea value={counterparty} onChange={(event) => setCounterparty(event.target.value)} rows={7} /></label></div><label>Preferred position<input value={preferred} onChange={(event) => setPreferred(event.target.value)} placeholder="Optional" /></label><button className="button primary" disabled={source.length < 10 || counterparty.length < 10} onClick={() => run(async () => setResult(await api.compare(source, counterparty, preferred, useLlm, provider)))}><ArrowRightLeft size={16} /> Compare clauses</button>{result && <div className="result-json"><pre>{JSON.stringify(result, null, 2)}</pre></div>}</section>; }
