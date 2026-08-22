# 사주톡 — 아키텍처 개요

> 1,900원 AI 사주 상세 분석 서비스. 이 문서는 전체 설계의 요약본이며,
> 각 PHASE 진행 중 세부 결정(특히 사주 계산 기준)은 `docs/SAJU_RULES.md`와
> 각 모듈 코드 주석에 구체적으로 기록한다.

## 원칙

1. **계산과 해석의 분리**: 사주 계산(연/월/일/시주, 오행, 십신)은 `lib/saju`의
   순수 함수가 담당한다. AI(OpenAI)는 계산 결과 JSON을 입력받아 "해석 텍스트"만
   생성하며, 절대 사주 자체를 추측하지 않는다.
2. **결제 금액은 서버가 결정**: 클라이언트는 `productCode`만 보내고, 서버가
   `Product` 테이블에서 가격을 조회해 `Order.amount`를 확정한다. 클라이언트가
   보낸 금액은 어떤 단계에서도 신뢰하지 않는다.
3. **"성공 페이지 도달 = 결제 완료"로 처리하지 않는다**: 반드시 서버가 Toss
   승인 API를 호출하고, 응답을 DB의 `Order.amount`와 대조한 뒤에만 `PAID`로
   전환한다.
4. **AI 호출은 결제 건당 최대 1회**: `SajuReport.orderId`에 UNIQUE 제약을 걸어
   동일 주문에 대한 재생성을 DB 레벨에서 차단한다.
5. **미결제 사용자는 상세 결과에 접근할 수 없다**: `/result/[orderId]`는 매
   요청마다 서버에서 `Order.status === 'PAID'`를 재확인한다.

## 시스템 구성

```
Next.js (App Router, Vercel)
 ├─ app/            페이지 & 레이아웃
 ├─ app/api/*        Route Handlers (주문/결제/사주계산/AI/관리자)
 ├─ components/       UI 컴포넌트
 ├─ lib/
 │   ├─ saju/         사주 계산 엔진 (외부 의존 없는 순수 로직 + 절기 계산 라이브러리)
 │   ├─ ai/           OpenAI 프롬프트 & 파싱
 │   ├─ payments/      Toss 결제 승인/취소 클라이언트
 │   └─ prisma.ts      Prisma Client 싱글턴
 ├─ prisma/schema.prisma
 ├─ types/            공유 타입
 └─ utils/            범용 유틸(포맷팅, 검증 등)
```

## DB 개요

`User`(선택) · `BirthProfile` · `SajuCalculation` · `SajuReport` · `Product` ·
`Order` · `Payment` · `AdminUser` · `AiGenerationLog` (+ 제안: `RefundLog`,
`WebhookEvent`, `DailyStat`). 상세 컬럼과 관계는 PHASE 2에서 `prisma/schema.prisma`로
구현하며, 이 문서의 최초 대화 응답에 전체 ERD 설명이 포함되어 있다.

## 결제 검증 3단계 (요약)

1. 금액 검증: Toss 승인 응답의 `totalAmount` === `Order.amount`
2. 주문 상태 검증: `READY` 상태에서만 승인 처리, 트랜잭션 + 조건부 UPDATE
3. 중복 검증: `Payment.paymentKey` UNIQUE + 조건부 UPDATE 결과 0 rows면 idempotent 응답

## PHASE 로드맵

| PHASE | 내용 | 상태 |
|---|---|---|
| 1 | 프로젝트 생성 (Next.js/TS/Tailwind, 폴더 구조, env) | ✅ 완료 |
| 2 | DB 설계 (Prisma schema, Supabase 연결) | 예정 |
| 3 | 사주 계산 엔진 | 예정 |
| 4 | 무료 결과 화면 | 예정 |
| 5 | AI 분석 | 예정 |
| 6 | 결제 (Toss 연동) | 예정 |
| 7 | 결제 검증 | 예정 |
| 8 | 유료 결과 화면 | 예정 |
| 9 | 관리자 페이지 | 예정 |
| 10 | SEO | 예정 |
| 11 | 배포 | 예정 |
