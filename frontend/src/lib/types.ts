export type Verdict = 'pass' | 'fix' | 'human';
export type Tone = 'done' | 'wait' | 'bad' | '';
export type StageKey = 'documents' | 'review' | 'build' | 'launch';
export type StageState = 'locked' | 'ready' | 'progress' | 'you' | 'reviewer' | 'done';
export interface Source { label: string; url: string }
export interface Compare { name: string; sent: string | null; expected: string }
export interface Finding { code: string; severity: 'error' | 'warning'; title: string; why: string; fix: string; python?: string; node?: string; evidence: string[]; source: Source; compare: Compare | null }
export interface Guide { step: string; means: string; causes: string[]; steps: string[]; need: string }
export interface Trace { id: number; step: string; ok: boolean; error: string | null; at: number; practice: boolean; findings: Finding[]; guide: Guide | null; facts: { name: string; value: string | null }[] }
export interface TraceRow { id: number; step: string; ok: boolean; error: string | null; at: number; practice: boolean; title: string | null; more: number }
export interface Stage { key: StageKey; name: string; state: StageState; note: string; share: number; target: number; days: number | null; late: boolean }
export interface Check { key: string; name: string; done: boolean }
export interface Tracker { documents: Stage; review: Stage; build: Stage; launch: Stage; checks: Check[] }
export interface Issue { title: string; fix: string }
export interface FileSlot { key: string; label: string; help: string; file: null | { id: number; filename: string; at: number; dispute: string | null; verdict: Verdict; findings: Issue[] } }
export interface Submission { verdict: Verdict; problems: (Issue & { verdict: Verdict })[]; files: FileSlot[]; ready: number; needed: number }
export interface Case { id: number; name: string; kind: string; kind_label: string; tin: string | null; licence_no: string | null; purpose: string | null; created: number; docs_status: 'draft' | 'submitted' | 'accepted' | 'returned'; docs_note: string | null; launch_status: 'none' | 'requested' | 'returned' | 'live'; launch_note: string | null; live_client_id: string | null; live_redirect: string | null; security_contact: string | null; claims: string[]; example: boolean }
export interface Stall { reasons: { text: string; who: string }[]; risk: null | { share: number; n: number; stage: string } }
export interface Overview { case: Case; tracker: Tracker; stall: Stall; submission: Submission; blockers: (Issue & { code: string })[]; next: { stage: StageKey; title: string; text: string; href: string | null; label: string | null } }
export interface Documents extends Submission { case: Case; locked: boolean; auto: boolean; claims: { key: string; label: string; sensitive: boolean }[] }
export interface Build { client_id: string; key: string | null; redirects: string[]; example: boolean; endpoints: Record<'authorize' | 'token' | 'userinfo' | 'jwks' | 'issuer', string>; checks: Check[]; requests: TraceRow[] }
export interface Question { id: number; text: string; at: number; waiting: boolean; answer: string | null; source: Source; from_guide: boolean; helpful: number | null }
export interface Options { kinds: { key: string; label: string }[]; faults: { key: string; label: string }[] }
