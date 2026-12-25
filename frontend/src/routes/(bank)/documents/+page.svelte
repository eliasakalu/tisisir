<script lang="ts">
	import Upload from '@lucide/svelte/icons/upload';
	import { onMount } from 'svelte';
	import { get, post, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import type { Documents } from '#lib/types.ts';
	import { verdictTone, verdictWord } from '#lib/words.ts';
	let d = $state<Documents | null>(null);
	let f = $state({ name: '', tin: '', licence_no: '', purpose: '', claims: [] as string[] });
	let over = $state(''), working = $state(''), arguing = $state(''), why = $state(''), saved = $state(false);
	const task = new Task(), files = new Task(), send = new Task(), prof = new Task();
	function take(x: Documents) { d = x; const c = x.case; f = { name: c.name, tin: c.tin ?? '', licence_no: c.licence_no ?? '', purpose: c.purpose ?? '', claims: [...c.claims] }; }
	const load = () => task.run(async () => take(await get<Documents>('/documents')));
	onMount(load);
	const has = (k: string) => d?.files.some((x) => x.key === k) ?? false;
	const changed = $derived(!!d && JSON.stringify([f.name, f.tin, f.licence_no, f.purpose, [...f.claims].sort()]) !== JSON.stringify([d.case.name, d.case.tin ?? '', d.case.licence_no ?? '', d.case.purpose ?? '', [...d.case.claims].sort()]));
	const save = (e: SubmitEvent) => { e.preventDefault(); return prof.run(async () => { take(await post<Documents>('/profile', f)); saved = true; setTimeout(() => (saved = false), 2500); }); };
	// Uploading keeps any profile text that is typed but not saved yet.
	const keep = (x: Documents) => { d = x; };
	const put = (key: string, list: FileList | null | undefined) => {
		const file = list?.[0];
		if (!file) return;
		working = key;
		return files.run(async () => {
			const b = new FormData();
			b.append('file', file);
			keep(await post<Documents>(`/documents/${key}`, b));
		});
	};
	const example = () => { working = 'nbe_licence'; return files.run(async () => keep(await post<Documents>('/documents/example-licence'))); };
	const dispute = (key: string) => { working = key; return files.run(async () => { keep(await post<Documents>(`/documents/${key}/dispute`, { why })); arguing = ''; why = ''; }); };
	const submit = () => send.run(async () => take(await post<Documents>('/submit')));
</script>

<svelte:head><title>Documents | Tisisir</title></svelte:head>
<div class="wrap page">
	<div class="stack"><h1>Documents</h1><p class="soft">This list is a working draft. FaydaVerse has not published an official one.</p></div>
	<Load data={d} error={task.error} retry={load} />
	{#if d}
		{#if d.case.docs_status === 'accepted'}<p class="note done" role="status">Accepted. There is nothing more to do here. <a href="/progress">See your progress</a></p>
		{:else if d.case.docs_status === 'submitted'}<p class="note wait" role="status">With a reviewer. You cannot change these until they decide.</p>
		{:else if d.case.docs_status === 'returned'}<p class="note bad">A reviewer returned these: {d.case.docs_note}</p>{/if}
		<div class="cols">
			<section class="stack">
				<h2>Files</h2>
				{#each d.files as x (x.key)}
					<article class={['card file', { over: over === x.key }]} aria-busy={files.busy && working === x.key}
						ondragover={(e) => { if (!d?.locked) { e.preventDefault(); over = x.key; } }} ondragleave={() => (over = '')}
						ondrop={(e) => { e.preventDefault(); over = ''; if (!d?.locked) put(x.key, e.dataTransfer?.files); }}>
						<div class="split"><h3>{x.label}</h3>{#if x.file}<Tag tone={verdictTone[x.file.verdict]}>{verdictWord[x.file.verdict]}</Tag>{:else}<Tag>Not uploaded</Tag>{/if}</div>
						<p class="small soft">{x.file ? x.file.filename : x.help}</p>
						{#each x.file?.findings ?? [] as i (i.title)}<p><strong>{i.title}.</strong> {i.fix}</p>{/each}
						{#if x.file?.dispute}<p class="small soft">You said: {x.file.dispute}</p>{/if}
						{#if !d.locked}
							<div class="row">
								<label class="btn plain pickfile"><Upload size={17} aria-hidden="true" />{files.busy && working === x.key ? 'Checking' : x.file ? 'Replace' : 'Choose file'}<input class="sr" type="file" accept=".pdf,.txt" disabled={files.busy} onchange={(e) => { put(x.key, e.currentTarget.files); e.currentTarget.value = ''; }} /><span class="sr">{x.label}</span></label>
								{#if d.case.example && x.key === 'nbe_licence' && x.file?.verdict === 'fix'}<button class="btn" onclick={example} disabled={files.busy}>Use the renewed licence</button>{/if}
								{#if x.file?.verdict === 'fix'}<button class="text" aria-expanded={arguing === x.key} onclick={() => (arguing = arguing === x.key ? '' : x.key)}>This check is wrong</button>{/if}
							</div>
							{#if arguing === x.key}<form class="stack" onsubmit={(e) => { e.preventDefault(); dispute(x.key); }}><label>Why is it wrong?<span class="hint">A person will look at the file instead.</span><input bind:value={why} maxlength="500" /></label><div><button class="btn plain" disabled={files.busy}>Send to a person</button></div></form>{/if}
						{/if}
						{#if files.error && working === x.key}<p class="err" role="alert">{files.error.message}</p>{/if}
					</article>
				{/each}
			</section>
			<div class="stack side">
				<form class="card" onsubmit={save}><fieldset class="stack" disabled={d.locked}>
					<h2>Your request</h2>
					<label>Institution name<input bind:value={f.name} aria-invalid={!!prof.at('name')} /></label>
					{#if has('tin_certificate')}<label>TIN<span class="hint">10 digits</span><input bind:value={f.tin} inputmode="numeric" /></label>{/if}
					{#if has('nbe_licence') || has('trade_licence')}<label>Licence number<input bind:value={f.licence_no} /></label>{/if}
					<label>How will you use Fayda?<span class="hint">Which service, and why it needs identity</span><textarea bind:value={f.purpose} maxlength="2000"></textarea></label>
					<fieldset><legend>Which user details do you need?</legend><div class="claims">{#each d.claims as c (c.key)}<label class="box"><input type="checkbox" value={c.key} bind:group={f.claims} />{c.label}{#if c.sensitive}<Tag tone="wait">Sensitive</Tag>{/if}</label>{/each}</div></fieldset>
					{#each d.problems as p (p.title)}<div class="stack tight"><div><Tag tone={verdictTone[p.verdict]}>{verdictWord[p.verdict]}</Tag></div><p><strong>{p.title}.</strong> {p.fix}</p></div>{/each}
					{#if prof.error}<p class="err" role="alert">{prof.error.message}</p>{/if}
					{#if !d.locked}<div class="row"><button class="btn plain" disabled={prof.busy}>Save request</button><span role="status" class="small">{saved ? 'Saved' : changed ? 'You have unsaved changes' : ''}</span></div>{/if}
				</fieldset></form>
				{#if !d.locked}
					<section class="card"><h2>{{ fix: 'Not ready to send yet', human: 'Ready to send', pass: 'Everything checks out' }[d.verdict]}</h2>
						<p class="soft">{d.verdict === 'fix' ? 'Fix the marked items and add any missing files.' : d.verdict === 'human' ? 'A person will look at the marked items.' : d.auto ? 'All checks passed, so your documents will be accepted at once.' : 'All checks passed. A reviewer will confirm.'}</p>
						{#if send.error}<p class="err" role="alert">{send.error.message}</p>{/if}
						<button class="btn" disabled={d.verdict === 'fix' || changed || send.busy} onclick={submit}>Send documents</button>
						{#if changed && d.verdict !== 'fix'}<p class="small soft">Save your request first.</p>{/if}</section>
				{/if}
			</div>
		</div>
	{/if}
</div>

<style>
	.cols { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 28px; align-items: start; }
	.side { gap: 20px; }
	.file { transition: border-color 0.16s, background 0.16s; padding: 20px; }
	.file.over { border-color: var(--accent); background: var(--accent-mist); }
	.pickfile { cursor: pointer; display: inline-flex; position: relative; }
	.pickfile:focus-within { outline: 3px solid var(--accent); outline-offset: 2px; }
	.text { border: 0; background: none; color: var(--accent); font-weight: 600; min-height: 44px; padding: 6px 8px; text-decoration: underline; text-underline-offset: 3px; }
	legend { font-weight: 600; padding: 0; margin-bottom: 6px; }
	.claims { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 2px 12px; }
	.box { display: flex; align-items: center; gap: 10px; font-weight: 400; min-height: 42px; }
	.box input { width: 19px; height: 19px; accent-color: var(--accent); }
	.tight { gap: 6px; }
	@media (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
</style>
