<script lang="ts">
	import { onMount } from 'svelte';
	import { get, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	interface M { cases: number; live: number; days: number | null; stages: { name: string; days: number | null; count: number }[]; first_time: [number, number]; questions: number | null; answer_hours: number | null; auto: [number, number]; example: boolean }
	let m = $state<M | null>(null);
	const task = new Task();
	const load = () => task.run(async () => (m = await get<M>('/staff/measures')));
	onMount(load);
	const n = (v: number | null) => (v === null ? 'No data' : v.toFixed(1));
	const most = $derived(Math.max(1, ...(m?.stages.map((s) => s.days ?? 0) ?? [])));
</script>

<svelte:head><title>Measures | Tisisir</title></svelte:head>
<div class="wrap page">
	<div class="stack"><h1>Pilot measures</h1><p class="soft">The four measures in the challenge brief, taken from recorded events.</p></div>
	<Load data={m} error={task.error} retry={load} />
	{#if m}
		{#if m.example}<p class="note wait">These numbers come from invented institutions. They are not results.</p>{/if}
		<dl class="big">
			<div><dt>Days from request to go-live</dt><dd>{n(m.days)}</dd><dd class="sub">Median of {m.live} live, against about 14 today</dd></div>
			<div><dt>Complete the first time</dt><dd>{m.first_time[1] ? `${m.first_time[0]} of ${m.first_time[1]}` : 'No data'}</dd><dd class="sub">First submissions accepted</dd></div>
			<div><dt>Questions per partner</dt><dd>{n(m.questions)}</dd><dd class="sub">Across {m.cases} institution{m.cases === 1 ? '' : 's'}</dd></div>
			<div><dt>Hours to an answer</dt><dd>{n(m.answer_hours)}</dd><dd class="sub">Median. {m.auto[0]} of {m.auto[1]} answered at once</dd></div>
		</dl>
		<section class="card"><h2>Days in each stage</h2><table><thead><tr><th scope="col">Stage</th><th scope="col">Median days</th><th scope="col"><span class="sr">Bar</span></th><th scope="col">Finished cases</th></tr></thead><tbody>{#each m.stages as s (s.name)}<tr><td>{s.name}</td><td>{n(s.days)}</td><td class="bar"><svg viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true"><rect width={((s.days ?? 0) / most) * 100} height="8" /></svg></td><td>{s.count}</td></tr>{/each}</tbody></table></section>
	{/if}
</div>

<style>
	.big { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 28px; border-block: 1px solid var(--rule); padding-block: 26px; }
	dt { font-weight: 600; } dd { margin: 6px 0 4px; font-size: 2.5rem; font-weight: 720; letter-spacing: -0.03em; line-height: 1.1; font-variant-numeric: tabular-nums; }
	dd.sub { margin: 0; font-size: 0.92rem; font-weight: 400; letter-spacing: 0; line-height: 1.5; color: var(--soft); }
	.bar { width: 40%; } .bar svg { width: 100%; height: 10px; } .bar rect { fill: #12998c; }
	@media (max-width: 640px) { .bar, th:nth-child(3) { display: none; } }
</style>
