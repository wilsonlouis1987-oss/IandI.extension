import handler from '@/lib/server/handlers/razorpay-webhook';

// POST /api/razorpay-webhook (see lib/server/handlers/razorpay-webhook.js). Runs on every request, never cached at build time.
export const dynamic = 'force-dynamic';
export const POST = (request) => handler(request);
