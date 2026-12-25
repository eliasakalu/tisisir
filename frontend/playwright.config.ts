import { defineConfig } from '@playwright/test';

// Start the app first: python app.py. CHROME can name an installed browser.
export default defineConfig({
	testDir: 'tests',
	timeout: 90_000,
	workers: 1,
	reporter: 'list',
	use: {
		baseURL: process.env.SITE ?? 'http://localhost:8000',
		viewport: { width: 1280, height: 860 },
		launchOptions: process.env.CHROME ? { executablePath: process.env.CHROME } : {},
		screenshot: 'only-on-failure'
	},
	outputDir: '/tmp/tisisir-e2e'
});
