// Toss Payments 서버 API 클라이언트. Secret Key는 이 파일에서만 사용하며,
// 절대 클라이언트로 내려보내지 않는다.
//
// 참고: 위젯(JS SDK)은 결제창 UI만 담당한다. "실제로 결제됐는지"는 반드시 이 서버
// API(결제 승인/조회/취소)로만 확인한다 - 요구사항 4의 핵심 원칙.

const TOSS_API_BASE = "https://api.tosspayments.com/v1";

export class TossApiError extends Error {
  constructor(
    message: string,
    public readonly code: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

function authHeader(): string {
  const secretKey = process.env.TOSS_SECRET_KEY;
  if (!secretKey) {
    throw new Error("TOSS_SECRET_KEY 환경변수가 설정되지 않았습니다.");
  }
  return `Basic ${Buffer.from(`${secretKey}:`).toString("base64")}`;
}

// Toss Payment 객체. 실제 응답에는 결제수단에 따라 더 많은 필드(card/virtualAccount 등)가
// 있지만, 우리 서버가 검증에 직접 사용하는 필드만 명시적으로 타입을 두고 나머지는
// rawResponse로 그대로 보존한다.
export interface TossPayment {
  paymentKey: string;
  orderId: string;
  status: string; // "DONE" | "CANCELED" | "PARTIAL_CANCELED" | ... (Toss 문서 기준)
  totalAmount: number;
  method: string | null;
  approvedAt: string | null;
  requestedAt: string | null;
  [key: string]: unknown;
}

async function tossFetch(path: string, init: RequestInit): Promise<TossPayment> {
  const res = await fetch(`${TOSS_API_BASE}${path}`, {
    ...init,
    headers: {
      Authorization: authHeader(),
      "Content-Type": "application/json",
      ...init.headers,
    },
  });

  const body = (await res.json().catch(() => null)) as
    | (TossPayment & { code?: string; message?: string })
    | null;

  if (!res.ok) {
    throw new TossApiError(
      body?.message ?? `Toss API 요청이 실패했습니다 (HTTP ${res.status})`,
      body?.code ?? "UNKNOWN_ERROR",
      res.status,
    );
  }
  if (!body) {
    throw new TossApiError("Toss API 응답을 파싱하지 못했습니다.", "INVALID_RESPONSE", res.status);
  }
  return body;
}

export interface ConfirmPaymentInput {
  paymentKey: string;
  orderId: string;
  /** 반드시 서버(DB의 Order.amount)가 결정한 값이어야 한다. 클라이언트 입력을 그대로 넣지 않는다. */
  amount: number;
}

export function confirmPayment(input: ConfirmPaymentInput): Promise<TossPayment> {
  return tossFetch("/payments/confirm", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export interface CancelPaymentInput {
  cancelReason: string;
  /** 지정하지 않으면 전액 취소. */
  cancelAmount?: number;
}

export function cancelPayment(paymentKey: string, input: CancelPaymentInput): Promise<TossPayment> {
  return tossFetch(`/payments/${encodeURIComponent(paymentKey)}/cancel`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}
