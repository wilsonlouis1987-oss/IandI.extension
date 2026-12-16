import handler from '@/lib/server/handlers/contact';

// POST /api/contact (see lib/server/handlers/contact.js). Runs on every request, never cached at build time.
export const dynamic = 'force-dynamic';
export const POST = (request) => handler(request);
