import type { StageState, Tone, Verdict } from './types';

export const stateWord: Record<StageState, string> = { locked: 'Locked', ready: 'Ready', progress: 'In progress', you: 'Needs you', reviewer: 'With reviewer', done: 'Done' };
export const verdictWord: Record<Verdict, string> = { pass: 'Checked', fix: 'Needs fixing', human: 'A person will check' };
export const verdictTone: Record<Verdict, Tone> = { pass: 'done', fix: 'bad', human: 'wait' };

export function ago(at: number) {
	const s = Math.max(0, Date.now() / 1000 - at);
	for (const [size, name] of [[86400, 'day'], [3600, 'hour'], [60, 'minute']] as const) {
		if (s >= size) {
			const n = Math.floor(s / size);
			return `${n} ${name}${n === 1 ? '' : 's'} ago`;
		}
	}
	return 'just now';
}
export const days = (n: number) => `${n.toFixed(1)} day${n.toFixed(1) === '1.0' ? '' : 's'}`;

export function save(name: string, text: string) {
	const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
	const a = Object.assign(document.createElement('a'), { href: url, download: name });
	document.body.append(a);
	a.click();
	a.remove();
	setTimeout(() => URL.revokeObjectURL(url), 1000);
}
