import handler from '@/lib/server/handlers/create-order';

// POST /api/create-order (see lib/server/handlers/create-order.js). Runs on every request, never cached at build time.
export const dynamic = 'force-dynamic';
export const POST = (request) => handler(request);
