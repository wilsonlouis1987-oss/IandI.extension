import handler from '@/lib/server/handlers/admin';

// POST /api/admin (see lib/server/handlers/admin.js). Runs on every request, never cached at build time.
export const dynamic = 'force-dynamic';
export const POST = (request) => handler(request);
