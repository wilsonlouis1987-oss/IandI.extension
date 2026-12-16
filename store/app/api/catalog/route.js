import handler from '@/lib/server/handlers/catalog';

// GET /api/catalog (see lib/server/handlers/catalog.js). Runs on every request, never cached at build time.
export const dynamic = 'force-dynamic';
export const GET = (request) => handler(request);
