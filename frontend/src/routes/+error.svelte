<script lang="ts">
	import { page } from '$app/state';
</script>

<svelte:head><title>Page not found | Tisisir</title></svelte:head>
<div class="wrap page"><div class="card"><h1>{page.status === 404 ? 'This page does not exist' : 'Something went wrong'}</h1><p>{page.status === 404 ? 'The address may be old or misspelled.' : 'Reload the page. If it happens again, go back to the start.'}</p><div class="row"><a class="btn" href="/">Go to the start</a><a class="btn plain" href="/errors">Open the error guide</a></div></div></div>
