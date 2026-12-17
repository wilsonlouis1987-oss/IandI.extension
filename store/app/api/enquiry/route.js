import handler from '@/lib/server/handlers/enquiry';

// POST /api/enquiry from the company website's enquiry form (see lib/server/handlers/enquiry.js).
// OPTIONS answers the browser's cross-site check before the POST. Runs on every request, never cached.
export const dynamic = 'force-dynamic';
export const POST = (request) => handler(request);
export const OPTIONS = (request) => handler(request);
