import { RequestHandler } from 'express';

const MINUTE = 60_000;
const DAY = 24 * 60 * MINUTE;

/** Protects the paid model from one heavy visitor and from a runaway day. Counts live in memory. */
export function rateLimit(perMinute: number, perDay: number): RequestHandler {
  const visitors = new Map<string, { count: number; until: number }>();
  let day = { count: 0, until: 0 };

  return (req, res, next) => {
    const now = Date.now();
    if (visitors.size > 10_000) {
      for (const [ip, { until }] of visitors) if (until <= now) visitors.delete(ip);
    }
    if (day.until <= now) day = { count: 0, until: now + DAY };

    const ip = req.ip ?? 'unknown';
    let visitor = visitors.get(ip);
    if (!visitor || visitor.until <= now) {
      visitor = { count: 0, until: now + MINUTE };
      visitors.set(ip, visitor);
    }
    if (visitor.count >= perMinute) {
      res.setHeader('Retry-After', Math.ceil((visitor.until - now) / 1000));
      return res.status(429).json({ error: 'একটু বেশি দ্রুত প্রশ্ন আসছে। এক মিনিট পরে আবার চেষ্টা করুন।' });
    }
    if (day.count >= perDay) {
      return res.status(429).json({ error: 'আজকের প্রশ্নের সীমা শেষ হয়েছে। পরে আবার আসুন।' });
    }
    visitor.count += 1;
    day.count += 1;
    return next();
  };
}
