<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { Overview, StageKey, Tone } from '#lib/types.ts';
	import { days, verdictTone, verdictWord } from '#lib/words.ts';
	let { o, stage, actions }: { o: Overview; stage: StageKey; actions?: Snippet } = $props();
	const s = $derived(o.tracker[stage]);
	const c = $derived(o.case);
	const text = $derived.by((): string => {
		if (stage === 'documents') return { draft: 'Each file is checked as you upload it.', returned: c.docs_note ?? '', submitted: 'All files are sent.', accepted: 'All files are accepted.' }[c.docs_status];
		if (stage === 'review') return { draft: 'Review starts when the documents are sent.', returned: 'The documents went back to the institution.', submitted: 'FaydaVerse is checking the items the rules could not settle.', accepted: 'The documents are accepted.' }[c.docs_status];
		if (stage === 'build') return s.state === 'done' ? 'All four checks passed from the app itself.' : 'Sign in to the test service from your own app until all four checks pass.';
		return { none: 'FaydaVerse makes the final decision.', returned: c.launch_note ?? '', requested: 'FaydaVerse is making the final check.', live: 'The live client ID has been issued.' }[c.launch_status];
	});
	const rows = $derived.by((): [string, string, Tone][] => {
		if (stage === 'documents') return o.submission.files.map((f) => [f.label, f.file ? verdictWord[f.file.verdict] : 'Not uploaded', f.file ? verdictTone[f.file.verdict] : '']);
		if (stage === 'build') return o.tracker.checks.map((k) => [k.name, k.done ? 'Passed' : 'To do', k.done ? 'done' : '']);
		if (stage === 'launch') return c.launch_status === 'live' ? [['Live client ID', c.live_client_id ?? '', 'done']] : [['Documents', c.docs_status === 'accepted' ? 'Done' : 'Open', c.docs_status === 'accepted' ? 'done' : ''], ['Test checks', o.tracker.build.state === 'done' ? 'Done' : 'Open', o.tracker.build.state === 'done' ? 'done' : '']];
		return [['Who acts now', s.state === 'done' ? 'Nobody' : s.state === 'reviewer' ? 'FaydaVerse' : 'The institution', '']];
	});
</script>

<section class="glass panel" aria-live="polite">
	<h2>{s.name}</h2>
	<p>{text}</p>
	<dl>
		{#each rows as [k, v, tone] (k)}<div><dt>{k}</dt><dd class={tone}>{v}</dd></div>{/each}
		{#if s.days !== null}<div><dt>Time so far</dt><dd class={s.late ? 'bad' : ''}>{days(s.days)}, target {s.target}</dd></div>{/if}
	</dl>
	{#if actions}<div class="act">{@render actions()}</div>{/if}
</section>

<style>
	.panel { padding: 24px; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
	h2 { font-size: 1.5rem; }
	p { color: var(--soft); }
	dl { margin: 6px 0 14px; }
	dl div { display: flex; justify-content: space-between; gap: 14px; padding: 11px 0; border-top: 1px solid var(--rule); }
	dd { margin: 0; font-weight: 600; text-align: right; overflow-wrap: anywhere; color: var(--soft); }
	dd.done { color: var(--done); } dd.wait { color: var(--wait); } dd.bad { color: var(--bad); }
	.act { margin-top: auto; display: grid; gap: 10px; }
</style>
