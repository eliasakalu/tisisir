import type { Options } from './types';

interface User { name: string; role: 'partner' | 'staff'; example: boolean; institution?: string }
interface Session { csrf: string; ready: boolean; user: User | null }

export const session = $state<Session & { loaded: boolean; failed: boolean }>({ csrf: '', ready: true, user: null, loaded: false, failed: false });

export class ApiError extends Error {
	constructor(message: string, public code = '', public field: string | null = null, public status = 0) {
		super(message);
	}
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
	const form = body instanceof FormData;
	try {
		return await fetch(`/api${path}`, {
			method,
			headers: method === 'GET' ? {} : { 'X-CSRF-Token': session.csrf, ...(form ? {} : { 'Content-Type': 'application/json' }) },
			body: body === undefined ? undefined : form ? body : JSON.stringify(body)
		});
	} catch {
		throw new ApiError('We could not reach the server. Check your connection and try again.', 'offline');
	}
}

async function call<T>(method: string, path: string, body?: unknown, again = true): Promise<T> {
	const r = await send(method, path, body);
	let data: any = null;
	try { data = await r.json(); } catch { /* handled below */ }
	if (r.ok && data) return data as T;
	const e = data?.error;
	if (e?.code === 'csrf' && again) {
		// The page was open for a long time. Get a fresh token and repeat the request once.
		await refresh();
		return call<T>(method, path, body, false);
	}
	if (r.status === 401) session.user = null;
	if (r.status === 413 && !e) throw new ApiError('That file is too large. The limit is 4 MB.', '413', null, 413);
	throw new ApiError(e?.message ?? 'Something failed on our side. Try again in a moment.', e?.code, e?.field ?? null, r.status);
}

export const get = <T>(path: string) => call<T>('GET', path);
export const post = <T>(path: string, body: unknown = {}) => call<T>('POST', path, body);

export async function refresh() {
	try {
		Object.assign(session, await call<Session>('GET', '/session', undefined, false), { loaded: true, failed: false });
	} catch {
		session.failed = true;
		session.loaded = true;
	}
}

/** Sign in, out or switch. Each of these answers with the new session. */
export async function enter(path: string, body: unknown = {}) {
	Object.assign(session, await post<Session>(path, body));
}

/** One action at a time, with its error kept next to the form that caused it. */
export class Task {
	busy = $state(false);
	error = $state<ApiError | null>(null);
	async run<T>(fn: () => Promise<T>): Promise<T | undefined> {
		if (this.busy) return;
		this.busy = true;
		this.error = null;
		try {
			return await fn();
		} catch (e) {
			this.error = e instanceof ApiError ? e : new ApiError('Something went wrong on this page. Reload and try again.');
		} finally {
			this.busy = false;
		}
	}
	at(field: string) {
		return this.error?.field === field ? this.error.message : null;
	}
}

let options: Promise<Options> | null = null;
export const getOptions = () => (options ??= get<Options>('/options').catch((e) => { options = null; throw e; }));
