import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

// The built site goes to ../public. Vercel serves it from its CDN, and Flask serves it on your computer.
export default defineConfig({
	plugins: [
		sveltekit({
			adapter: adapter({ pages: '../public', assets: '../public', fallback: 'app.html' }),
			csp: {
				mode: 'hash',
				directives: {
					'default-src': ['self'],
					'img-src': ['self', 'data:'],
					'style-src': ['self', 'unsafe-inline'],
					'object-src': ['none'],
					'base-uri': ['none']
				}
			}
		})
	],
	build: { assetsInlineLimit: 0 }, // inlined fonts would be blocked by the security policy
	server: { proxy: { '/api': 'http://localhost:8000', '/sandbox': 'http://localhost:8000' } }
});
