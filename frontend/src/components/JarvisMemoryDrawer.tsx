import { useEffect, useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import { authHeaders } from '../lib/api';

type ProfileItem = {
  key: string;
  value: string;
  category: string;
  pinned: boolean;
  source: string;
};

type WorkItem = {
  id: number;
  project: string;
  summary: string;
  ts: number;
};

type WorkflowItem = {
  name: string;
  phrase: string;
  description: string;
  actions: string[];
  enabled: boolean;
  builtin: boolean;
};

type AppAlias = {
  alias: string;
  target: string;
  kind: string;
  notes: string;
};

type Snapshot = {
  profile: ProfileItem[];
  memory_facts: string[];
  work_log: WorkItem[];
  workflows: WorkflowItem[];
  apps: AppAlias[];
  categories: string[];
};

export function JarvisMemoryDrawer({
  onClose,
  onPersonaChange,
}: {
  onClose: () => void;
  onPersonaChange?: (mode: 'jarvis' | 'ultron') => void;
}) {
  const [data, setData] = useState<Snapshot | null>(null);
  const [persona, setPersona] = useState<'jarvis' | 'ultron'>('jarvis');
  const [tab, setTab] = useState<'profile' | 'work' | 'workflows' | 'apps'>('profile');
  const [err, setErr] = useState('');

  // Form states
  const [profCat, setProfCat] = useState('preference');
  const [profVal, setProfVal] = useState('');
  const [workProj, setWorkProj] = useState('');
  const [workSum, setWorkSum] = useState('');
  const [wfPhrase, setWfPhrase] = useState('');
  const [wfActions, setWfActions] = useState('');
  const [appAlias, setAppAlias] = useState('');
  const [appTarget, setAppTarget] = useState('');
  const [appKind, setAppKind] = useState<'app' | 'url'>('app');

  const load = async () => {
    try {
      const [memRes, perRes] = await Promise.all([
        fetch('/v1/ultron/jarvis/memory', { headers: authHeaders() }),
        fetch('/v1/ultron/jarvis/persona', { headers: authHeaders() }),
      ]);
      if (!memRes.ok) throw new Error(`HTTP ${memRes.status}`);
      setData(await memRes.json());
      if (perRes.ok) {
        const p = await perRes.json();
        if (p?.mode === 'ultron' || p?.mode === 'jarvis') setPersona(p.mode);
      }
      setErr('');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load memory');
    }
  };

  const switchPersona = async (mode: 'jarvis' | 'ultron') => {
    const r = await fetch('/v1/ultron/jarvis/persona', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ mode }),
    });
    if (r.ok) {
      setPersona(mode);
      onPersonaChange?.(mode);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const addProfile = async () => {
    if (!profVal.trim()) return;
    const r = await fetch('/v1/ultron/jarvis/profile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ value: profVal.trim(), category: profCat, pinned: true }),
    });
    if (r.ok) {
      setProfVal('');
      void load();
    }
  };

  const delProfile = async (key: string) => {
    await fetch(`/v1/ultron/jarvis/profile/${encodeURIComponent(key)}`, {
      method: 'DELETE',
      headers: authHeaders(),
    });
    void load();
  };

  const addWork = async () => {
    if (!workSum.trim()) return;
    const r = await fetch('/v1/ultron/jarvis/work', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ project: workProj.trim() || 'general', summary: workSum.trim() }),
    });
    if (r.ok) {
      setWorkSum('');
      void load();
    }
  };

  const delWork = async (id: number) => {
    await fetch(`/v1/ultron/jarvis/work/${id}`, { method: 'DELETE', headers: authHeaders() });
    void load();
  };

  const addWorkflow = async () => {
    if (!wfPhrase.trim()) return;
    const r = await fetch('/v1/ultron/jarvis/workflows', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({
        name: wfPhrase.trim(),
        phrase: wfPhrase.trim(),
        actions: wfActions.split(',').map((s) => s.trim()).filter(Boolean),
      }),
    });
    if (r.ok) {
      setWfPhrase('');
      setWfActions('');
      void load();
    }
  };

  const delWorkflow = async (name: string) => {
    await fetch(`/v1/ultron/jarvis/workflows/${encodeURIComponent(name)}`, {
      method: 'DELETE',
      headers: authHeaders(),
    });
    void load();
  };

  const addApp = async () => {
    if (!appAlias.trim() || !appTarget.trim()) return;
    const r = await fetch('/v1/ultron/jarvis/apps', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ alias: appAlias.trim(), target: appTarget.trim(), kind: appKind }),
    });
    if (r.ok) {
      setAppAlias('');
      setAppTarget('');
      void load();
    }
  };

  const delApp = async (alias: string) => {
    await fetch(`/v1/ultron/jarvis/apps/${encodeURIComponent(alias)}`, {
      method: 'DELETE',
      headers: authHeaders(),
    });
    void load();
  };

  return (
    <div className="jv-scrim" onClick={onClose}>
      <aside
        tabIndex={-1}
        className="jv-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="J.A.R.V.I.S. Memory and Workflows"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="jv-drawer-head">
          <h2>J.A.R.V.I.S. Memory</h2>
          <button className="jv-icon" onClick={onClose} aria-label="Close memory panel">
            <X size={18} />
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, padding: '6px 10px', border: '1px solid var(--line)', borderRadius: 8 }}>
          <span style={{ fontSize: 12, color: 'var(--muted)' }}>Active Persona</span>
          <div style={{ display: 'flex', gap: 6 }}>
            {(['jarvis', 'ultron'] as const).map((m) => (
              <button
                key={m}
                onClick={() => switchPersona(m)}
                style={{
                  padding: '4px 10px',
                  borderRadius: 6,
                  border: '1px solid var(--line)',
                  background: persona === m ? 'var(--acc)' : 'transparent',
                  color: persona === m ? '#041016' : 'var(--text)',
                  fontSize: 11,
                  fontWeight: 600,
                  cursor: 'pointer',
                  textTransform: 'uppercase',
                }}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {(['profile', 'work', 'workflows', 'apps'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              style={{
                padding: '6px 10px',
                borderRadius: 8,
                border: '1px solid var(--line)',
                background: tab === t ? 'var(--acc)' : 'transparent',
                color: tab === t ? '#041016' : 'var(--text)',
                fontSize: 12,
                fontWeight: 600,
                cursor: 'pointer',
                textTransform: 'uppercase',
              }}
            >
              {t}
            </button>
          ))}
        </div>

        {err && <p style={{ color: '#ff6b6b', fontSize: 13 }}>{err}</p>}

        {tab === 'profile' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', gap: 6 }}>
              <select
                value={profCat}
                onChange={(e) => setProfCat(e.target.value)}
                style={{ height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 8px' }}
              >
                {(data?.categories ?? ['preference', 'taste', 'habit', 'project', 'rule', 'identity']).map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
              <input
                value={profVal}
                onChange={(e) => setProfVal(e.target.value)}
                placeholder="Add preference, taste, or rule..."
                style={{ flex: 1, height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
              />
              <button className="jv-icon" onClick={addProfile} aria-label="Add memory"><Plus size={16} /></button>
            </div>
            {(data?.profile ?? []).map((p) => (
              <div key={p.key} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '8px 10px', border: '1px solid var(--line)', borderRadius: 8 }}>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--acc)', textTransform: 'uppercase' }}>{p.category} · {p.source}</div>
                  <div style={{ fontSize: 13 }}>{p.value}</div>
                </div>
                <button className="jv-icon" onClick={() => delProfile(p.key)} aria-label={`Delete ${p.key}`}><Trash2 size={14} /></button>
              </div>
            ))}
          </div>
        )}

        {tab === 'work' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              value={workProj}
              onChange={(e) => setWorkProj(e.target.value)}
              placeholder="Project name (e.g. OpenUltron)"
              style={{ height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
            />
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                value={workSum}
                onChange={(e) => setWorkSum(e.target.value)}
                placeholder="What did we finish or work on?"
                style={{ flex: 1, height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
              />
              <button className="jv-icon" onClick={addWork} aria-label="Log work"><Plus size={16} /></button>
            </div>
            {(data?.work_log ?? []).map((w) => (
              <div key={w.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '8px 10px', border: '1px solid var(--line)', borderRadius: 8 }}>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--acc)' }}>{w.project}</div>
                  <div style={{ fontSize: 13 }}>{w.summary}</div>
                </div>
                <button className="jv-icon" onClick={() => delWork(w.id)} aria-label="Delete work item"><Trash2 size={14} /></button>
              </div>
            ))}
          </div>
        )}

        {tab === 'workflows' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              value={wfPhrase}
              onChange={(e) => setWfPhrase(e.target.value)}
              placeholder="Voice phrase (e.g. coding mode)"
              style={{ height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
            />
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                value={wfActions}
                onChange={(e) => setWfActions(e.target.value)}
                placeholder="Actions (comma-separated: system_status, last_work)"
                style={{ flex: 1, height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
              />
              <button className="jv-icon" onClick={addWorkflow} aria-label="Add workflow"><Plus size={16} /></button>
            </div>
            {(data?.workflows ?? []).map((wf) => (
              <div key={wf.name} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '8px 10px', border: '1px solid var(--line)', borderRadius: 8 }}>
                <div>
                  <div style={{ fontSize: 12, color: 'var(--acc)' }}>"{wf.phrase}"</div>
                  <div style={{ fontSize: 12, color: 'var(--muted)' }}>{wf.description || wf.actions.join(', ')}</div>
                </div>
                {!wf.builtin && (
                  <button className="jv-icon" onClick={() => delWorkflow(wf.name)} aria-label={`Delete ${wf.name}`}><Trash2 size={14} /></button>
                )}
              </div>
            ))}
          </div>
        )}

        {tab === 'apps' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                value={appAlias}
                onChange={(e) => setAppAlias(e.target.value)}
                placeholder="Alias (e.g. code)"
                style={{ width: 110, height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
              />
              <select
                value={appKind}
                onChange={(e) => setAppKind(e.target.value as 'app' | 'url')}
                style={{ height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 6px' }}
              >
                <option value="app">app</option>
                <option value="url">url</option>
              </select>
              <input
                value={appTarget}
                onChange={(e) => setAppTarget(e.target.value)}
                placeholder="App name or https://..."
                style={{ flex: 1, height: 36, borderRadius: 8, background: '#0a1a22', color: 'var(--text)', border: '1px solid var(--line)', padding: '0 10px' }}
              />
              <button className="jv-icon" onClick={addApp} aria-label="Add app alias"><Plus size={16} /></button>
            </div>
            {(data?.apps ?? []).map((a) => (
              <div key={a.alias} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '8px 10px', border: '1px solid var(--line)', borderRadius: 8 }}>
                <div>
                  <div style={{ fontSize: 12, color: 'var(--acc)' }}>{a.alias} ({a.kind})</div>
                  <div style={{ fontSize: 12, color: 'var(--muted)' }}>{a.target}</div>
                </div>
                <button className="jv-icon" onClick={() => delApp(a.alias)} aria-label={`Delete ${a.alias}`}><Trash2 size={14} /></button>
              </div>
            ))}
          </div>
        )}
      </aside>
    </div>
  );
}
