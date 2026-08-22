// 매우 단순한 in-memory sliding-window rate limiter.
// Vercel 서버리스 환경에서는 인스턴스가 여러 개로 뜰 수 있어 완벽한 전역 제한은
// 아니지만(요청이 다른 인스턴스로 분산되면 각각 별도로 카운트됨), 단일 사용자의
// 짧은 시간 내 반복 요청을 걸러내는 최소한의 방어선으로는 충분하다. 트래픽이 늘어나면
// Upstash Redis 등 외부 저장소 기반으로 교체하는 것을 권장한다.
const buckets = new Map<string, number[]>();

export interface RateLimitResult {
  ok: boolean;
  remaining: number;
}

export function rateLimit(key: string, limit: number, windowMs: number): RateLimitResult {
  const now = Date.now();
  const windowStart = now - windowMs;
  const timestamps = (buckets.get(key) ?? []).filter((t) => t > windowStart);

  if (timestamps.length >= limit) {
    buckets.set(key, timestamps);
    return { ok: false, remaining: 0 };
  }

  timestamps.push(now);
  buckets.set(key, timestamps);
  return { ok: true, remaining: limit - timestamps.length };
}

export function getClientIp(request: Request): string {
  const forwardedFor = request.headers.get("x-forwarded-for");
  if (forwardedFor) return forwardedFor.split(",")[0].trim();
  return request.headers.get("x-real-ip") ?? "unknown";
}
