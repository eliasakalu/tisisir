<script lang="ts">
	import { post, Task } from '#lib/api.svelte.ts';
	import LogResult, { type Result } from '#lib/ui/LogResult.svelte';
	let log = $state(''), result = $state<Result | null>(null);
	const task = new Task();
	const sample = `POST https://fayda.example/v1/esignet/oauth/v2/token
{"alg": "RS256", "typ": "JWT"}
{"iss": "client-b", "sub": "client-b", "aud": "https://fayda.example", "iat": 1712913520000, "exp": 1712913820000, "jti": "7c1e"}
400 {"error": "invalid_assertion"}`;
	const read = (e?: SubmitEvent) => { e?.preventDefault(); return task.run(async () => (result = await post<Result>('/diagnose', { log }))); };
</script>

<svelte:head><title>Diagnose | Tisisir</title></svelte:head>
<div class="wrap page">
	<div class="stack"><h1>Diagnose a log</h1><p class="soft">Paste what your server sent and what came back, even from Fayda's own test area. Nothing you paste here is saved.</p></div>
	<form class="card" onsubmit={read}>
		<label>Your log<textarea bind:value={log} rows="10" maxlength="60000" aria-invalid={!!task.at('log')}></textarea></label>
		{#if task.error}<p class="err" role="alert">{task.error.message}</p>{/if}
		<div class="row"><button class="btn" disabled={task.busy}>Find the cause</button><button type="button" class="btn plain" onclick={() => { log = sample; read(); }}>Use a sample log</button>{#if log}<button type="button" class="btn plain" onclick={() => { log = ''; result = null; task.error = null; }}>Clear</button>{/if}</div>
	</form>
	<div class="stack" aria-live="polite">{#if result}<LogResult r={result} />{/if}</div>
</div>

<style>textarea { font: 0.94rem/1.6 var(--mono); }</style>
