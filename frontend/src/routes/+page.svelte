<script lang="ts">
	import { goto } from '$app/navigation';
	import { enter, post, session, Task } from '#lib/api.svelte.ts';
	import Findings from '#lib/ui/Findings.svelte';
	import LogResult, { type Result } from '#lib/ui/LogResult.svelte';
	import Tracker from '#lib/ui/Tracker.svelte';
	import type { StageKey, Trace, Tracker as T } from '#lib/types.ts';

	let log = $state('');
	let result = $state<Result | null>(null);
	let run = $state<Trace | null>(null);
	let picked = $state('');
	let area: HTMLElement | undefined = $state();
	const find = new Task();
	const open = new Task();
	const samples = [['aud_issuer', 'Wrong audience'], ['milliseconds', 'Times in milliseconds'], ['wrong_key', 'Wrong private key'], ['json_body', 'Sent as JSON'], ['slash', 'Extra slash']];

	const show = () => setTimeout(() => area?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
	const read = (e: SubmitEvent) => {
		e.preventDefault();
		return find.run(async () => { result = await post<Result>('/diagnose', { log }); run = null; picked = ''; show(); });
	};
	const sample = (k: string) => find.run(async () => { picked = k; run = await post<Trace>('/try', { fault: k }); result = null; show(); });
	const example = () => open.run(async () => { await enter('/example'); await goto('/progress'); });

	let stage = $state<StageKey>('build');
	const s = (key: StageKey, name: string, state: any, note: string, share: number) => ({ key, name, state, note, share, target: 0, days: null, late: false });
	const picture: T = {
		documents: s('documents', 'Documents', 'done', 'Sent', 1), review: s('review', 'Review', 'reviewer', 'With FaydaVerse', 0.5),
		build: s('build', 'Build and test', 'progress', '2 of 4 checks', 0.5), launch: s('launch', 'Go live', 'locked', 'Needs both tracks', 0),
		checks: [{ key: 'a', name: 'Test sign-in', done: true }, { key: 'b', name: 'User details', done: true }, { key: 'c', name: 'Second sign-in', done: false }, { key: 'd', name: 'No warnings', done: false }]
	};
	const about: Record<StageKey, [string, string]> = {
		documents: ['Mistakes surface at upload', 'Names, TINs, licence numbers and dates are checked in seconds. Ethiopian and Gregorian dates both work.'],
		review: ['People handle the unusual', 'When every check passes, documents can be accepted at once. A reviewer sees only what the rules could not settle.'],
		build: ['Testing starts on day one', 'Developers get their own test client the moment they register. They never wait for the paperwork.'],
		launch: ['A person approves', 'Both tracks meet here. FaydaVerse makes the final decision and issues the live client ID.']
	};
</script>

<svelte:head><title>Tisisir: connect to Fayda without the guesswork</title></svelte:head>
<section class="hero wrap">
	<h1>Fayda said no.<br />Find out exactly why.</h1>
	<p>Paste the error from your Fayda sign-in. Tisisir names the field that is wrong and shows the code to fix it.</p>
	<form class="ask glass" onsubmit={read}>
		<label class="sr" for="log">Your error or log</label>
		<textarea id="log" bind:value={log} rows="3" maxlength="60000" placeholder="Paste an error, a request or a full log" aria-invalid={!!find.at('log')} aria-describedby="log-help"></textarea>
		<div class="under"><span class="small soft" id="log-help">Not saved. Private keys and tokens are never stored.</span><button class="btn" disabled={find.busy}>Find the cause</button></div>
	</form>
	{#if find.error}<p class="err" role="alert">{find.error.message}</p>{/if}
	<div class="samples" role="group" aria-label="Run a real failing request">
		<span>Or run a failing request:</span>
		{#each samples as [k, name] (k)}<button type="button" aria-pressed={picked === k} disabled={find.busy} onclick={() => sample(k)}>{name}</button>{/each}
	</div>
</section>

<div class="wrap result stack" bind:this={area} aria-live="polite">
	{#if run}
		<p class="said">Fayda would answer only <code>{run.error}</code>. Tisisir answers:</p>
		<Findings findings={run.findings} brief />
	{:else if result}
		<LogResult r={result} brief />
	{/if}
	{#if run || result}<p><a href="/diagnose">Open the full diagnosis page</a></p>{/if}
</div>

<section class="wrap road">
	<div class="intro">
		<h2>One request, two tracks, no waiting in line</h2>
		<p class="soft">FaydaVerse says connecting one institution takes about 14 days. Paperwork and testing can move at the same time, and everyone can see who has to act.</p>
	</div>
	<div class="board">
		<Tracker t={picture} bind:selected={stage} />
		<div class="glass side" aria-live="polite">
			<h3>{about[stage][0]}</h3>
			<p>{about[stage][1]}</p>
			<div class="go">
				<button class="btn" onclick={example} disabled={open.busy}>Open an example workspace</button>
				{#if open.error}<p class="err" role="alert">{open.error.message}</p>{:else}<p class="small soft">No account needed. Try it as a bank, then as a reviewer.</p>{/if}
			</div>
		</div>
	</div>
</section>

<section class="wrap facts">
	<div><h2>Built for the person who gets the error</h2></div>
	<ul>
		<li><h3>It shows its evidence</h3><p class="soft">Rules make the diagnosis, and every result lists the facts behind it. If a log is not enough, it says what to add.</p></li>
		<li><h3>Your private key stays with you</h3><p class="soft">Your browser makes the key pair. The server refuses anything that contains the private half.</p></li>
		<li><h3>Answers name their source</h3><p class="soft">Common questions are answered at once from the Fayda guide and the eSignet specification. The rest go to a person.</p></li>
	</ul>
</section>

<section class="wrap last">
	<h2>Ready to connect your institution?</h2>
	<div class="row"><a class="btn" href={session.user ? (session.user.role === 'staff' ? '/staff' : '/progress') : '/register'}>{session.user ? 'Go to your workspace' : 'Start connecting'}</a><a class="btn plain" href="/how-it-works">See how it works</a></div>
</section>

<style>
	.hero { padding-top: clamp(48px, 8vw, 92px); display: grid; justify-items: center; text-align: center; gap: 20px; }
	.hero h1 { font-size: clamp(2.5rem, 7.2vw, 4.9rem); line-height: 1; letter-spacing: -0.042em; font-weight: 760; }
	.hero > p:not(.err) { font-size: clamp(1.06rem, 1.7vw, 1.24rem); color: var(--soft); max-width: 54ch; }
	.ask { width: 100%; max-width: 780px; padding: 8px; margin-top: 10px; border-radius: 16px; text-align: left; background: rgba(255, 255, 255, 0.8); }
	.ask:focus-within { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent), var(--lift); }
	.ask textarea { border: 0; background: none; font: 1rem/1.55 var(--mono); padding: 14px; min-height: 96px; outline: none; box-shadow: none !important; }
	.ask textarea::placeholder { font-family: var(--sans); font-size: 1.08rem; color: #5a6b7a; }
	.under { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; padding: 6px 6px 6px 14px; }
	.samples { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 8px; color: var(--soft); }
	.samples span { width: 100%; }
	.samples button { border: 1px solid #c4d0d9; background: rgba(255, 255, 255, 0.75); border-radius: 8px; padding: 8px 14px; min-height: 44px; font-weight: 550; color: var(--ink); }
	.samples button:hover, .samples [aria-pressed='true'] { border-color: var(--accent); color: var(--accent); background: #fff; }
	.result { max-width: 828px; padding-top: 30px; scroll-margin: 100px; }
	.said { font-size: 1.08rem; }
	.road { padding-top: clamp(64px, 9vw, 116px); display: grid; gap: 36px; }
	.intro { display: grid; gap: 12px; max-width: 700px; }
	.intro h2, .facts h2, .last h2 { font-size: clamp(1.75rem, 3.6vw, 2.6rem); line-height: 1.08; letter-spacing: -0.032em; }
	.intro p { font-size: 1.08rem; }
	.board { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 30px; }
	.side { padding: 26px; display: flex; flex-direction: column; gap: 12px; }
	.side h3 { font-size: 1.4rem; line-height: 1.18; letter-spacing: -0.02em; }
	.side p { color: var(--soft); }
	.go { margin-top: auto; display: grid; gap: 10px; }
	.facts { padding-top: clamp(64px, 9vw, 116px); display: grid; grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr); gap: 40px; }
	.facts ul { list-style: none; padding: 0; }
	.facts li { padding: 22px 0; border-top: 1px solid var(--rule); display: grid; gap: 6px; }
	.facts li:first-child { padding-top: 0; border: 0; }
	.facts li h3 { font-size: 1.2rem; }
	.last { padding-block: clamp(64px, 9vw, 116px); display: grid; gap: 22px; justify-items: center; text-align: center; }
	.last .row { justify-content: center; }
	@media (max-width: 1020px) { .board { grid-template-columns: 1fr; } .facts { grid-template-columns: 1fr; gap: 26px; } }
	@media (max-width: 520px) { .under .btn { width: 100%; } }
</style>
