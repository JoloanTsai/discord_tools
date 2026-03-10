import { defineConfig } from 'vite';

export default defineConfig({
    // Env prefix — VITE_DISCORD_CLIENT_ID becomes import.meta.env.VITE_DISCORD_CLIENT_ID
    envDir: '../../',  // reads .env from project root

    server: {
        port: 5173,
        // Proxy /api/* to our FastAPI backend during development
        proxy: {
            '/api': {
                target: 'http://localhost:8080',
                changeOrigin: true,
            },
        },
        allowedHosts: ['joloan.dpdns.org'],
    },

    build: {
        outDir: '../static_build',
        emptyOutDir: true,
    },
});
