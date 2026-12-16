import handler from '@/lib/server/handlers/licence';

// POST /api/licence (see lib/server/handlers/licence.js). Runs on every request, never cached at build time.
export const dynamic = 'force-dynamic';
export const POST = (request) => handler(request);
