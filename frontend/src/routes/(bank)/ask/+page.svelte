<script lang="ts">
	import { onMount } from 'svelte';
	import { get, post, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import type { Question } from '#lib/types.ts';
	import { ago } from '#lib/words.ts';
	interface Data { questions: Question[]; languages: boolean }
	let d = $state<Data | null>(null), text = $state(''), language = $state('English');
	const task = new Task(), ask = new Task(), vote = new Task();
	const load = () => task.run(async () => (d = await get<Data>('/questions')));
	onMount(load);
	const send = (q: string) => ask.run(async () => { d = await post<Data>('/questions', { text: q, language }); text = ''; });
	const rate = (id: number, helpful: boolean) => vote.run(async () => (d = await post<Data>(`/questions/${id}/feedback`, { helpful })));
	const common = ['Is there a client secret?', 'How long should the assertion last?', 'How do I get names in Amharic?', 'Why does it work on my computer but not on the server?'];
</script>

<svelte:head><title>Ask | Tisisir</title></svelte:head>
<div class="wrap page narrow">
	<div class="stack"><h1>Ask</h1><p class="soft">If our sources cover your question, you get the answer now. If not, a person at FaydaVerse gets it.</p></div>
	<form class="card" onsubmit={(e) => { e.preventDefault(); send(text); }}>
		<label>Your question<textarea bind:value={text} rows="3" maxlength="1000" aria-invalid={!!ask.at('text')}></textarea></label>
		{#if d?.languages}<label>Answer in<select bind:value={language}><option>English</option><option>Amharic</option><option>Afaan Oromo</option><option>Tigrinya</option></select></label>{/if}
		{#if ask.error}<p class="err" role="alert">{ask.error.message}</p>{/if}
		<div><button class="btn" disabled={ask.busy}>Ask</button></div>
	</form>
	<Load data={d} error={task.error} retry={load} />
	{#if d && !d.questions.length}<section class="stack"><h2>Others often ask</h2><div class="common">{#each common as q (q)}<button onclick={() => send(q)} disabled={ask.busy}>{q}</button>{/each}</div></section>{/if}
	{#if vote.error}<p class="err" role="alert">{vote.error.message}</p>{/if}
	<div class="stack" aria-live="polite">
		{#each d?.questions ?? [] as q (q.id)}
			<article class="card"><h2>{q.text}</h2>
				{#if q.waiting}<div><Tag tone="wait">With a person</Tag></div><p class="soft">Asked {ago(q.at)}. The answer will appear here.</p>
				{:else}<p>{q.answer}</p><p class="small soft">Source: {#if q.source.url}<a href={q.source.url} target={q.source.url.startsWith('/') ? undefined : '_blank'} rel="noopener noreferrer">{q.source.label}</a>{:else}{q.source.label}{/if}</p>
					{#if q.from_guide && q.helpful === null}<div class="row"><button class="btn plain" onclick={() => rate(q.id, true)}>This answers it</button><button class="btn plain" onclick={() => rate(q.id, false)}>Send to a person</button></div>{/if}{/if}</article>
		{/each}
	</div>
</div>

<style>
	.narrow { max-width: 820px; }
	.common { display: grid; gap: 8px; }
	.common button { text-align: left; border: 1px solid var(--rule); background: #fff; border-radius: 10px; padding: 14px 16px; font-weight: 550; }
	.common button:hover { border-color: var(--accent); color: var(--accent); }
</style>
