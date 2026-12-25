import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { spawn, spawnSync } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const problems: string[] = [];
test.beforeEach(({ page }) => {
	problems.length = 0;
	page.on('pageerror', (e) => problems.push(String(e)));
	page.on('console', (m) => { if (m.type() === 'error' && !/status of 4\d\d/.test(m.text())) problems.push(m.text()); });
});
test.afterEach(() => expect(problems).toEqual([]));

const shots = process.env.SHOTS;
async function healthy(page: Page, name: string) {
	for (const [w, h] of [[360, 780], [768, 1024], [1440, 900]]) {
		await page.setViewportSize({ width: w, height: h });
		await page.waitForTimeout(120);
		expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${name} scrolls sideways at ${w}`).toBeLessThanOrEqual(0);
		if (shots) await page.screenshot({ path: `${shots}/${name}-${w}.png`, fullPage: true });
	}
	await page.evaluate(() => scrollTo(0, 0)); // the fixed menu bar would otherwise cover buttons
	const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
	expect(axe.violations.map((v) => `${name}: ${v.id} ${v.nodes[0].target}`)).toEqual([]);
	await page.setViewportSize({ width: 1280, height: 860 });
}

test('home explains a pasted error and a planted failure', async ({ page }) => {
	await page.goto('/');
	await expect(page.getByRole('heading', { level: 1 })).toContainText('Find out exactly why');
	await healthy(page, 'home');
	await page.getByRole('button', { name: 'Find the cause' }).click();
	await expect(page.getByRole('alert')).toContainText('Paste an error');
	await page.getByRole('button', { name: 'Wrong audience' }).click();
	await expect(page.getByRole('heading', { name: 'The aud claim is not the token endpoint' })).toBeVisible();
	await expect(page.locator('ins')).toContainText('/sandbox/oauth/v2/token');
	await page.getByRole('button', { name: 'Node.js' }).click();
	await expect(page.locator('pre')).toContainText('crypto.randomUUID');
	await healthy(page, 'home-result');
	await page.getByLabel('Your error or log').fill('400 {"error":"invalid_redirect_uri"}');
	await page.getByRole('button', { name: 'Find the cause' }).click();
	await expect(page.getByText('To find the exact cause, add')).toBeVisible();
	for (const t of ['Documents', 'Review', 'Go live']) await page.locator('.tile', { hasText: t }).first().click();
	await expect(page.getByText('A person approves')).toBeVisible();
});

test('every sample on the home page gives a cause', async ({ page }) => {
	await page.goto('/');
	for (const b of await page.locator('.samples button').all()) {
		await b.click();
		await expect(b).toHaveAttribute('aria-pressed', 'true');
		await expect(page.locator('.result article').first()).toContainText('Fix:');
	}
});

test('copy buttons copy', async ({ page, context }) => {
	await context.grantPermissions(['clipboard-read', 'clipboard-write']);
	await page.goto('/');
	await page.getByRole('button', { name: 'Wrong audience' }).click();
	await page.getByRole('button', { name: 'Copy code' }).click();
	await expect(page.getByRole('button', { name: 'Copied' })).toBeVisible();
	expect(await page.evaluate(() => navigator.clipboard.readText())).toContain('jwt.encode');
});

test('tour, error guide and diagnosis work without an account', async ({ page }) => {
	await page.goto('/how-it-works');
	for (const n of ['the corrected file', 'a failed sign-in', 'the corrected sign-in', 'going live']) {
		await healthy(page, 'tour');
		await page.getByRole('button', { name: 'Next: ' + n }).click();
	}
	await expect(page.getByRole('button', { name: 'Open an example workspace' })).toBeVisible();
	await page.getByRole('button', { name: 'Back' }).click();
	await page.goto('/errors');
	await expect(page.getByText('20 of 20 codes')).toBeVisible();
	await page.getByRole('searchbox').fill('invalid grant');
	await page.locator('summary').first().click();
	await expect(page.getByText('Store the original verifier')).toBeVisible();
	await healthy(page, 'errors');
	await page.getByRole('searchbox').fill('zzz');
	await expect(page.getByText('No code matches')).toBeVisible();
	await page.goto('/errors#invalid_scope');
	await expect(page.locator('#invalid_scope')).toHaveAttribute('open', '');
	await page.goto('/diagnose');
	await page.getByRole('button', { name: 'Use a sample log' }).click();
	await expect(page.getByRole('heading', { name: 'The times are in milliseconds' })).toBeVisible();
	await expect(page.getByRole('heading', { name: 'The aud claim is not the token endpoint' })).toBeVisible();
	await healthy(page, 'diagnose');
	await page.getByRole('button', { name: 'Clear' }).click();
	await expect(page.getByLabel('Your log')).toHaveValue('');
});

test('the whole journey in the example workspace', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('button', { name: 'Open an example workspace' }).click();
	await expect(page).toHaveURL('/progress');
	await expect(page.getByRole('heading', { level: 1, name: 'Abay Bank' })).toBeVisible();
	await healthy(page, 'progress');
	for (const k of ['Review', 'Build and test', 'Go live', 'Documents']) {
		await page.locator('.tile', { has: page.getByText(k, { exact: true }) }).click();
		await expect(page.locator('.panel h2')).toHaveText(k);
	}
	await page.getByRole('link', { name: 'Open documents' }).first().click();
	await expect(page.getByText('This licence has expired')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Send documents' })).toBeDisabled();
	await healthy(page, 'documents');
	await page.getByRole('button', { name: 'Use the renewed licence' }).click();
	await expect(page.getByText('Everything checks out')).toBeVisible();
	await page.getByRole('checkbox', { name: /Fayda number/ }).check();
	await expect(page.getByText('You have unsaved changes')).toBeVisible();
	await page.getByRole('button', { name: 'Save request' }).click();
	await expect(page.getByText('You asked for sensitive data')).toBeVisible();
	await page.getByRole('button', { name: 'Send documents' }).click();
	await expect(page.getByText('With a reviewer. You cannot')).toBeVisible();

	await page.getByRole('link', { name: 'Build', exact: true }).click();
	await healthy(page, 'build');
	await page.getByRole('button', { name: 'Run it' }).click();
	await expect(page.getByRole('heading', { name: 'One thing is wrong' })).toBeVisible();
	await healthy(page, 'request');
	for (let i = 0; i < 2; i++) {
		await page.getByRole('link', { name: 'Try another request' }).click();
		await page.getByRole('combobox').selectOption({ label: 'A correct sign-in' });
		await page.getByRole('button', { name: 'Run it' }).click();
		await expect(page.getByRole('heading', { name: 'This request passed' })).toBeVisible();
	}
	await page.getByRole('link', { name: 'Go live', exact: true }).click();
	await expect(page.getByText('Documents are not accepted yet')).toBeVisible();
	await healthy(page, 'launch');

	await page.getByRole('link', { name: 'Ask', exact: true }).click();
	await page.getByRole('button', { name: 'Is there a client secret?' }).click();
	await expect(page.getByText('Fayda accepts only private_key_jwt')).toBeVisible();
	await page.getByRole('button', { name: 'Send to a person' }).click();
	await expect(page.getByText('With a person', { exact: true })).toBeVisible();
	await healthy(page, 'ask');

	await page.getByRole('button', { name: 'Reviewer' }).click();
	await expect(page).toHaveURL('/staff');
	await healthy(page, 'queue');
	await page.getByRole('button', { name: /^Stuck/ }).click();
	await expect(page.getByRole('link', { name: 'Awash Example Wallet' })).toBeVisible();
	await page.getByRole('button', { name: /^All/ }).click();
	await page.getByRole('searchbox').fill('abay');
	await expect(page.locator('tbody tr')).toHaveCount(1);
	const q = page.locator('article', { hasText: 'Is there a client secret?' });
	await q.getByRole('button', { name: 'Answer' }).click();
	await q.getByLabel('Answer', { exact: true }).fill('No. Sign a JWT with your private key.');
	await q.getByRole('button', { name: 'Send answer' }).click();
	await expect(q).toHaveCount(0);
	await page.getByRole('link', { name: 'Abay Bank', exact: true }).first().click();
	await healthy(page, 'case');
	const dl = page.waitForEvent('download');
	await page.getByRole('link', { name: /^Download/ }).first().click();
	expect((await dl).suggestedFilename()).toContain('.txt');
	await page.getByRole('button', { name: 'Return', exact: true }).click();
	await page.getByRole('button', { name: 'Return to Abay Bank' }).click();
	await expect(page.getByRole('alert')).toContainText('Say what');
	await page.getByRole('button', { name: 'Cancel' }).click();
	await page.getByRole('button', { name: 'Accept documents' }).click();
	await expect(page.getByRole('button', { name: 'Accept documents' })).toHaveCount(0);

	await page.getByRole('button', { name: 'Bank', exact: true }).click();
	await page.getByRole('link', { name: 'Go live', exact: true }).click();
	await page.getByLabel(/Live redirect address/).fill('http://localhost/cb');
	await page.getByRole('button', { name: 'Ask to go live' }).click();
	await expect(page.getByText('The live redirect address is not safe to use')).toBeVisible();
	await page.getByLabel(/Live redirect address/).fill('https://bank.example.et/callback');
	await page.getByLabel(/Security contact/).fill('security@bank.example.et');
	await page.getByRole('button', { name: 'Ask to go live' }).click();
	await expect(page.getByRole('heading', { name: 'Sent to FaydaVerse' })).toBeVisible();
	await page.getByRole('button', { name: 'Reviewer' }).click();
	await page.getByRole('link', { name: 'Abay Bank', exact: true }).first().click();
	await page.getByLabel(/Live client ID/).fill('live-abay-1');
	await page.getByRole('button', { name: 'Approve going live' }).click();
	await page.getByRole('link', { name: 'Measures' }).click();
	await expect(page.getByText('They are not results')).toBeVisible();
	await healthy(page, 'measures');
	await page.getByRole('button', { name: 'Bank', exact: true }).click();
	await expect(page.getByRole('heading', { name: 'You are live on Fayda' })).toBeVisible();
	await healthy(page, 'progress-live');
	await page.getByRole('button', { name: 'Sign out' }).click();
	await expect(page.getByRole('link', { name: 'Start connecting' }).first()).toBeVisible();
});

for (const lang of ['Python', 'Node.js'] as const) {
	test(`a new bank connects with the downloaded ${lang} app`, async ({ page }) => {
		const port = lang === 'Python' ? 5051 : 5052, dir = mkdtempSync(join(tmpdir(), 'bank-'));
		await page.goto('/register');
		await page.getByRole('button', { name: 'Create account' }).click();
		await expect(page.getByText('Enter the institution name')).toBeVisible();
		await healthy(page, 'register');
		await page.getByLabel(/Institution name/).fill('Real Test Bank');
		await page.getByLabel(/Kind of institution/).selectOption('bank');
		await page.getByLabel(/Your name/).fill('Dev');
		const email = `dev${Date.now()}@bank.test`;
		await page.getByLabel(/Work email/).fill(email);
		await page.getByLabel(/Password/).fill('a-long-password');
		await page.getByRole('button', { name: 'Create account' }).click();
		await expect(page).toHaveURL('/progress');
		await page.getByRole('link', { name: 'Build', exact: true }).click();
		await page.getByLabel(/Redirect addresses/).fill('http://bad.test/cb');
		await page.getByRole('button', { name: 'Save addresses' }).click();
		await expect(page.getByText('is not allowed')).toBeVisible();
		await page.getByLabel(/Redirect addresses/).fill(`http://localhost:${port}/callback`);
		await page.getByRole('button', { name: 'Save addresses' }).click();
		await expect(page.getByText('1 saved')).toBeVisible();
		let posted = '';
		page.on('request', (r) => { if (r.url().endsWith('/api/key')) posted = r.postData() ?? ''; });
		const env = page.waitForEvent('download');
		await page.getByRole('button', { name: 'Make a key pair' }).click();
		await (await env).saveAs(join(dir, 'fayda-test.env'));
		expect(Object.keys(JSON.parse(JSON.parse(posted).jwk)).sort()).toEqual(['e', 'kty', 'n']); // the private half never leaves
		const zip = page.waitForEvent('download');
		await page.getByRole('link', { name: lang }).click();
		await (await zip).saveAs(join(dir, 'c.zip'));
		spawnSync('python3', ['-c', 'import zipfile,sys,os;z=zipfile.ZipFile("c.zip");[open(os.path.basename(n),"wb").write(z.read(n)) for n in z.namelist()]'], { cwd: dir });
		const app = lang === 'Python' ? spawn('python3', ['example_app.py'], { cwd: dir }) : spawn('node', ['--env-file=fayda-test.env', 'example-app.mjs'], { cwd: dir });
		try {
			const bank = await page.context().newPage();
			await expect(async () => { await bank.goto(`http://localhost:${port}/`); }).toPass({ timeout: 15_000 });
			for (const t of ['Sign in with Fayda', 'Sign in again']) {
				await bank.getByRole('link', { name: t }).click();
				if (t === 'Sign in with Fayda') await healthy(bank, 'consent');
				await bank.getByRole('button', { name: 'Allow' }).click();
				await expect(bank.getByRole('heading', { name: 'Signed in as Test Person One' })).toBeVisible();
			}
			await bank.getByRole('link', { name: 'Sign in again' }).click();
			await bank.getByRole('button', { name: 'Refuse' }).click();
			await expect(bank.getByRole('heading', { name: /access_denied/ })).toBeVisible();
			await bank.close();
		} finally { app.kill(); }
		await page.bringToFront();
		await expect(page.getByText('0 of 4')).toBeVisible({ timeout: 12_000 }).catch(() => {});
		// "No warnings" needs the asked-for details to match the request, so declare the name first.
		await page.getByRole('link', { name: 'Documents', exact: true }).click();
		const file = page.locator('article', { hasText: 'TIN certificate' });
		await file.locator('input[type=file]').setInputFiles({ name: 'tin.txt', mimeType: 'text/plain', buffer: Buffer.from('Another bank, taxpayer certificate, TIN 1111111111 and more words') });
		await expect(file.getByText('Needs fixing')).toBeVisible();
		await file.getByRole('button', { name: 'This check is wrong' }).click();
		await file.getByLabel(/Why is it wrong/).fill('This is our registered short name');
		await file.getByRole('button', { name: 'Send to a person' }).click();
		await expect(file.getByText('A person will check')).toBeVisible();
		await file.locator('input[type=file]').setInputFiles({ name: 'photo.png', mimeType: 'image/png', buffer: Buffer.from('nope') });
		await expect(file.getByRole('alert')).toHaveText('Upload a PDF.');
		await page.getByRole('link', { name: 'Build', exact: true }).click();
		await expect(page.getByText('3 of 4')).toBeVisible();
		await page.getByRole('button', { name: 'Sign out' }).click();
		await page.goto('/documents');
		await expect(page).toHaveURL('/login?next=%2Fdocuments');
		await page.getByLabel('Email').fill(email);
		await page.getByLabel('Password').fill('wrong-password');
		await page.getByRole('button', { name: 'Sign in', exact: true }).click();
		await expect(page.getByRole('alert')).toContainText('do not match');
		await healthy(page, 'login');
		await page.getByLabel('Password').fill('a-long-password');
		await page.getByRole('button', { name: 'Sign in', exact: true }).click();
		await expect(page).toHaveURL('/documents');
		await page.goto('/staff');
		await expect(page.getByText('This page is for FaydaVerse reviewers')).toBeVisible();
	});
}

test('phone menu, missing pages and links', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 800 });
	await page.goto('/');
	const menu = page.getByRole('button', { name: 'Menu' });
	await menu.click();
	await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Error guide' })).toBeVisible();
	if (shots) await page.screenshot({ path: `${shots}/menu.png` });
	await page.keyboard.press('Escape');
	await expect(menu).toBeFocused();
	await menu.click();
	await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'How it works' }).click();
	await expect(page).toHaveURL('/how-it-works');
	await page.goto('/nothing-here');
	await expect(page.getByRole('heading', { name: 'This page does not exist' })).toBeVisible();
	const seen = new Set<string>(), todo = ['/'];
	while (todo.length) {
		const path = todo.pop()!;
		if (seen.has(path)) continue;
		seen.add(path);
		await page.goto(path);
		await expect(page.locator('main h1')).toBeVisible();
		await expect(page.locator('main h1')).not.toHaveText('This page does not exist');
		for (const href of await page.locator('a[href^="/"]').evaluateAll((as) => as.map((a) => a.getAttribute('href')!.split('#')[0]))) if (!href.startsWith('/api')) todo.push(href);
	}
	expect(seen.size).toBeGreaterThanOrEqual(6);
});
