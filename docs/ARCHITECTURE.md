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
 ├─ prisma.config.ts   Prisma CLI 설정 (Prisma 7, 프로젝트 루트 필수 위치)
 ├─ generated/prisma/  Prisma Client 자동 생성 코드 (gitignore, 커밋하지 않음)
 ├─ types/            공유 타입
 └─ utils/            범용 유틸(포맷팅, 검증 등)
```

`prisma.config.ts`와 `generated/`는 최초 제안 구조(§7)에 없었지만, Prisma 7의
필수 요구사항(CLI 설정 파일, 커스텀 Client output)이라 추가했다. 두 파일 모두
DB 관련 설정/생성물이므로 다른 폴더 규칙과 충돌하지 않는다.

## DB 개요

`User`(선택) · `BirthProfile` · `SajuCalculation` · `SajuReport` · `Product` ·
`Order` · `Payment` · `AdminUser` · `AiGenerationLog` (+ 제안: `RefundLog`,
`WebhookEvent`, `DailyStat`). 전체 컬럼과 관계는 [`prisma/schema.prisma`](../prisma/schema.prisma)에
구현되어 있다 (PHASE 2 완료).

### Prisma 7 관련 구조 결정 (중요)

이 프로젝트는 최신 안정 버전인 **Prisma 7**을 사용한다. Prisma 5/6 시절의 예제와
다음 지점에서 구조가 다르므로, 이후 PHASE에서 Prisma를 다룰 때 반드시 이 규칙을
따른다.

- `datasource db` 블록에 `url = env("DATABASE_URL")`을 적지 않는다. 대신 프로젝트
  루트의 `prisma.config.ts`가 `DATABASE_URL`을 읽어 CLI(migrate/studio/seed)에 전달한다.
- Prisma Client는 `node_modules/@prisma/client`가 아니라 **커스텀 output 경로**
  (`generated/prisma`, 프로젝트 루트에 생성)로 생성된다. `.gitignore`에 등록되어 있으며
  `npm run db:generate`(`prisma generate`)로 재생성한다. `package.json`의 `postinstall`
  스크립트가 배포 시 자동으로 이를 실행한다.
- PostgreSQL 연결은 **driver adapter**(`@prisma/adapter-pg`)를 통해서만 이루어진다.
  `new PrismaClient()`을 어댑터 없이 호출하면 즉시 에러가 발생한다. 런타임에서는
  `lib/prisma.ts`의 싱글턴(`prisma`)을 사용한다.
- 시드 스크립트는 `prisma/seed.ts`이며 `npm run db:seed`(`prisma db seed`)로 실행한다.
  `Product` 테이블에 `SAJU_DETAIL`(1,900원) 상품 1건을 upsert한다.

로컬 개발 시 실제 PostgreSQL(예: `docker run -p 5432:5432 ... postgres`, 또는 로컬 설치)에
`DATABASE_URL`을 연결한 뒤 `npm run db:migrate`로 마이그레이션을 적용한다. 운영에서는
Supabase PostgreSQL의 연결 문자열을 그대로 `DATABASE_URL`에 넣고
`npm run db:deploy`(`prisma migrate deploy`)로 적용한다(PHASE 11에서 다룸).

`package.json`의 `overrides.deepmerge-ts`: `prisma@7.9.1`이 의존하는
`@prisma/config`가 `deepmerge-ts<8.0.0`(스택 소진 취약점,
[GHSA-ggr8-5vv4-36mx](https://github.com/advisories/GHSA-ggr8-5vv4-36mx))을 물고
있어 `npm audit`가 high severity로 표시했다. `prisma`를 6.x로 내리는
`npm audit fix --force` 대신, npm `overrides`로 `deepmerge-ts`만 8.0.2로
강제 승격했다 — 8.0.0의 유일한 breaking change는 `deepmergeCustom` 제네릭
순서(타입 레벨만 영향, 컴파일된 `@prisma/config` 런타임 코드는 영향 없음)이며,
override 적용 후 `npm audit`가 0건, `prisma validate`/`migrate status`/
`db seed`와 전체 테스트·빌드가 모두 정상 동작함을 확인했다.

## 결제 검증 3단계 (요약)

1. 금액 검증: Toss 승인 응답의 `totalAmount` === `Order.amount`
2. 주문 상태 검증: `READY` 상태에서만 승인 처리, 트랜잭션 + 조건부 UPDATE
3. 중복 검증: `Payment.paymentKey` UNIQUE + 조건부 UPDATE 결과 0 rows면 idempotent 응답

### 익명 세션과 무료 결과 접근 제어 (PHASE 4)

회원가입 없이도 `lib/session.ts`가 `sajutalk_sid`라는 httpOnly 쿠키로 익명
세션을 발급한다(POST /api/saju/calculate 최초 호출 시 생성). `BirthProfile.sessionId`에
이 값을 저장하고, `/saju/free/[birthProfileId]` 페이지는 요청자의 세션 쿠키가
저장된 `sessionId`와 일치할 때만 결과를 보여준다(불일치·부재 시 404). ID 자체가
추측 불가능한 `cuid`이지만, 이 검사를 통해 다른 사람이 링크를 알아내도 개인 생년월일
정보를 볼 수 없도록 이중으로 방어한다. `/api/saju/calculate`, 이후 `/api/orders`,
`/api/admin/login` 등 민감한 엔드포인트에는 `lib/rateLimit.ts`의 in-memory
sliding-window 제한을 적용한다(단일 인스턴스 기준 방어선이며, 트래픽이 늘면 Upstash
Redis 등으로 교체 권장).

### AI 분석 구조 (PHASE 5)

`lib/ai`는 계산된 사주 JSON을 해석만 하고, 절대 사주 자체(간지/오행/십신)를 다시
계산하지 않는다.

- `lib/ai/prompt.ts`: 프롬프트 생성(순수 함수, 네트워크 호출 없음). **이름/생년월일/
  출생시간/출생국가·지역 등 원본 개인정보는 프롬프트에 포함하지 않는다** — 계산된
  간지·오행·십신 같은 추상화된 데이터만 전달한다(민감정보 최소 전송, 요구사항 36).
- `lib/ai/schema.ts`: 유료 리포트 구조화 출력 스키마(zod). OpenAI Responses API의
  Structured Outputs(`zodTextFormat`)로 스키마를 그대로 강제한다.
- `lib/ai/client.ts`: OpenAI 클라이언트, 기본 모델, 비용 추정치. 기본 모델은
  2026-08 기준 GPT-5.6 계열 중 비용 효율이 가장 높은 `gpt-5.6-luna`(env
  `OPENAI_MODEL`로 교체 가능) — 상품가 1,900원 대비 AI 비용을 최소화하기 위함
  (요구사항 16). **`MODEL_PRICING_USD_PER_1M`의 단가는 대략치이므로 실제 정산/원가
  계산 전 반드시 OpenAI 공식 가격 페이지에서 재확인·갱신할 것.**
- `lib/ai/generateSajuPaidReport.ts`: 프롬프트 생성 -> `responses.parse()` 호출 ->
  구조화된 결과 반환. **DB 저장(SajuReport/AiGenerationLog 생성)은 이 함수의 책임이
  아니다** — 결제 검증 플로우(PHASE 7)가 "이미 SajuReport가 있으면 재호출하지 않는다"는
  캐시 확인을 한 곳에서 강제하도록, 저장 책임을 호출부에 남겨두었다.
- 무료 결과는 PHASE 4에서 이미 규칙 기반(`lib/saju/insights.ts`)으로 구현되어
  AI를 전혀 호출하지 않는다.

### Toss 결제 연동 (PHASE 6)

`@tosspayments/tosspayments-sdk`(v2, 결제위젯/주문서형) 최신 패키지를 사용한다.
설치된 패키지에 번들된 타입 정의(`types/index.d.ts`)를 직접 확인해 최신 API로
구현했다(오래된 `payment-widget-sdk`/v1 예제를 쓰지 않음).

- `POST /api/orders`: 클라이언트는 `birthProfileId`만 보낸다. 서버가 `Product`
  테이블에서 가격을 조회해 `Order.amount`를 확정하고(클라이언트가 보낸 `amount`
  필드는 애초에 스키마에 없어 무시된다), 무작위 `orderId`로 `READY` 주문을 만든다.
  본인 세션 소유의 `BirthProfile`에 대해서만 주문을 만들 수 있다.
- `components/checkout/TossCheckout.tsx`: `loadTossPayments(NEXT_PUBLIC_TOSS_CLIENT_KEY)`
  -> `tossPayments.widgets({ customerKey: ANONYMOUS })`(회원가입 없는 비회원 결제,
  패키지가 공식 제공하는 `ANONYMOUS` 상수 사용) -> `setAmount`(서버가 내려준 금액) ->
  `renderPaymentMethods`/`renderAgreement` -> `requestPayment({ orderId, orderName,
  successUrl, failUrl })`(Redirect 방식).
- `/payment/fail`: Toss가 붙여주는 `code`/`message`/`orderId` 쿼리 파라미터를 읽어
  안내 문구를 보여주고, 해당 주문이 본인 세션 소유의 `READY` 상태일 때만 `FAILED`로
  전환한다(안전한 방향으로만 상태를 옮기므로 위조되어도 위험하지 않음).
- `/payment/success`의 실제 결제 승인/검증 로직은 PHASE 7에서 구현한다.

### 결제 검증 구조 (PHASE 7) — 실제 구현

- `lib/toss/client.ts`: Toss REST API(승인/취소) 서버 전용 클라이언트. Secret Key는
  이 파일에서만 사용하고, Basic Auth(`secretKey:` base64)로 호출한다.
- `lib/payments/confirmOrder.ts`: 3중 검증을 코드로 강제한다.
  1. **중복 검증**: Order가 이미 `PAID`면 Toss를 다시 호출하지 않고 즉시
     idempotent 응답(`ALREADY_PAID`).
  2. **금액 검증(사전)**: 리다이렉트 쿼리의 `amount`가 DB `Order.amount`와
     다르면 Toss confirm API 자체를 호출하지 않는다.
  3. Toss confirm 호출 시 **보내는 금액도 DB의 `Order.amount`**(쿼리 파라미터가
     아님)를 사용한다.
  4. **금액 검증(사후)**: 응답의 `status !== "DONE"` 이거나 `totalAmount`가
     `Order.amount`와 다르면 즉시 취소 API를 호출해 승인을 되돌리고 `FAILED` 처리.
  5. **중복 검증(원자적)**: `updateMany({ where: { orderId, status: "READY" } })`로
     조건부 업데이트해 동시 요청 중 단 하나만 `PAID` 전환에 성공하도록 한다.
     0 rows면 이미 다른 요청이 처리한 것으로 보고 idempotent 응답.
  6. `Payment` 생성도 실패(고유키 충돌)하면 기존 레코드를 그대로 반환한다.
- `/payment/success`: `searchParams`의 `paymentKey`/`orderId`/`amount`를 읽어
  `confirmOrder()`를 호출한 뒤, 결과에 따라 성공/실패 화면을 보여준다.
  **"success URL 도달 = 결제 완료"로 간주하지 않는다** — 반드시 `confirmOrder()`
  내부에서 Toss confirm API 응답을 받아야 `PAID`로 바뀐다.
- `POST /api/payments/webhook`: 웹훅 payload의 내용을 신뢰하지 않는다. `orderId`/
  `paymentKey`만 꺼내 **같은 `confirmOrder()`를 재호출**할 뿐이며, `confirmOrder`는
  매번 우리 시크릿 키로 Toss에 직접 재확인하므로 위조된 웹훅으로는 실제 결제 없이
  `PAID`를 만들 수 없다. `WebhookEvent.eventId`로 중복 처리도 방지한다.
- `lib/payments/ensureSajuReport.ts`: `SajuReport.orderId` UNIQUE 제약과 결합해
  AI를 결제 건당 최대 1회만 호출한다. 결제 승인 직후(성공 페이지)와 결과 페이지의
  지연 생성(재시도) 양쪽에서 안전하게 재사용된다.
- `lib/payments/refundOrder.ts`: Toss 취소 API가 성공했을 때만 `Payment`/`Order`
  상태를 바꾼다. 관리자 UI 연결은 PHASE 9.
- **검증**: `lib/payments/confirmOrder.test.ts`가 실제 로컬 PostgreSQL에 대해
  Toss API만 모킹한 상태로 정상 승인/중복 호출/금액 조작/승인 실패/사후 검증 실패
  시나리오를 검증한다(6개 테스트, 실제 DB 트랜잭션까지 확인).

### 유료 결과 화면과 접근 차단 (PHASE 8)

`/result/[orderId]`는 매 요청마다 서버에서 다시 확인한다(요구사항 20) — 정적으로
캐시되지 않는 동적 페이지다.

1. `Order.sessionId`가 요청자의 세션 쿠키와 다르면(또는 주문 자체가 없으면) 정보
   노출 없이 404를 반환한다.
2. 세션은 맞지만 `Order.status !== "PAID"`면 404가 아니라 "아직 결제가 완료되지
   않았어요" 화면과 결제 페이지 링크를 보여준다(본인 소유 미결제 주문에 대한 UX 배려,
   보안 경계는 이미 1번에서 처리됨).
3. `SajuReport`가 아직 없으면(결제 직후 AI 생성이 실패했던 경우) `ensureSajuReport()`로
   한 번 더 생성을 시도한다 — PHASE 7에서 만든 멱등 함수를 그대로 재사용.
4. 기본 사주(4주)·오행·성격·재물운·직업운·연애운·결혼운·인간관계·연도별 운세·월별
   운세·종합분석을 모두 렌더링한다.

무료 결과 화면(PHASE 4)에는 `ShareKeywordsButton`으로 "내 사주 핵심 키워드 공유"
기능을 추가했다(요구사항 29) — 공유 텍스트에는 키워드와 일주 간지만 포함하고
이름·생년월일 등 개인정보는 절대 포함하지 않는다.

### 관리자 페이지와 인증 구조 (PHASE 9)

- **비밀번호**: `bcryptjs`(순수 JS, 서버리스 환경에서 네이티브 바인딩 이슈 없음)로
  해시. 공개 회원가입 화면은 없다 — 최초 관리자 계정은
  `npm run admin:create -- <email> <password>`(`scripts/create-admin.ts`)로
  운영자가 직접 생성한다.
- **세션**: 별도 세션 테이블 없이, `{adminId, exp}`를 HMAC-SHA256으로 서명한
  httpOnly 쿠키(`lib/admin/session.ts`)로 구현했다. 서명 키는 `ADMIN_SESSION_SECRET`
  환경변수(최초 제안 `.env.example`에는 없었지만, 서명 쿠키 방식을 채택하며 추가함 —
  `openssl rand -base64 32` 등으로 충분히 무작위하게 생성해야 한다).
- **가드**: 전역 `middleware.ts` 대신 `lib/admin/guard.ts`의 `requireAdminPage()`
  (Server Component, 미인증 시 `/admin`으로 리다이렉트)와 `getAdminFromSession()`
  (Route Handler, 미인증 시 401)를 각 관리자 페이지/API 최상단에서 호출한다.
  Edge 런타임에서는 Node `crypto`(HMAC)를 쓸 수 없어, 관리자 라우트는 기본
  Node.js 런타임(Route Handler/Server Component)에서만 동작하도록 이 방식을 택했다.
- **대시보드**(`lib/admin/stats.ts`): 오늘(KST 기준, `utils/kstDate.ts`)
  방문자/사주분석/결제건수/매출, 전체 주문/매출/환불액/결제전환율, 예상 정산액
  (`총 매출 − 예상 PG수수료 − 환불액`, `ESTIMATED_PG_FEE_RATE`는 대략치이며 UI에도
  "예상"으로 표기). "오늘 방문자"는 `lib/session.ts`에서 신규 익명 세션이 발급될
  때만 `DailyStat.visitCount`를 증가시켜 집계한다(완전한 애널리틱스가 아닌, 신규
  세션 수 기반 근사치임을 명시).
- **주문 검색/상세**(`lib/admin/orders.ts`): 주문번호/상태/날짜/금액으로 검색,
  상세 화면에서 상품·금액·상태·결제일·paymentKey·환불 여부를 보여준다.
- **환불**: `/admin/orders/[orderId]`의 `RefundButton` -> `POST
  /api/admin/orders/[orderId]/refund` -> PHASE 7의 `refundOrder()` 재사용. Toss
  취소 API가 성공했을 때만 상태를 바꾼다. `lib/payments/refundOrder.test.ts`로
  성공/실패/이미처리됨/존재하지않음 4개 시나리오를 실제 DB에 대해 검증했다.

### SEO (PHASE 10)

- `app/layout.tsx`: `metadataBase`, 제목 템플릿, `keywords`(요구사항 30의 키워드 목록
  전체), `openGraph`/`twitter` 메타데이터, `WebSite` JSON-LD(공식 가이드대로
  `<script type="application/ld+json">` + XSS 방지를 위한 `<` 이스케이프).
- `app/opengraph-image.tsx`: `next/og`의 `ImageResponse`로 공유 카드 이미지를
  코드로 생성(빌드 타임에 정적 최적화됨). 별도 폰트 파일 없이도 한글이 정상
  렌더링됨을 실제 이미지 생성 결과로 확인했다.
- `app/sitemap.ts` / `app/robots.ts`: 공개 정적 페이지(`/`, `/saju`, `/terms`,
  `/privacy`, `/refund`)만 sitemap에 포함하고, 개인화·비공개 경로
  (`/admin`, `/checkout`, `/payment`, `/result`, `/saju/free`, `/api`)는
  robots.txt에서 크롤링을 막는다.
- `/terms`, `/privacy`, `/refund`: 이용약관(면책조항 포함, 사주 결과를 의료·법률·
  투자 판단 근거로 쓰지 말 것을 명시), 개인정보처리방침(수집 항목 최소화, Toss/
  OpenAI 처리위탁 명시), 환불정책(전자상거래법 청약철회 제한 사유와 실제 환불
  가능 사유 구분)을 갖췄다. 문의처는 `ADMIN_EMAIL` 환경변수를 그대로 노출하고,
  값이 없으면 "운영자 이메일(관리자 설정 필요)"라고 명시적으로 표시해 실제
  설정 여부를 숨기지 않는다. 사업자등록번호 등 나머지 사업자 정보는 운영자가
  직접 채워야 한다.

### 배포 준비 (PHASE 11)

- `lib/prisma.ts`: `pg.Pool`을 직접 생성해 `@vercel/functions`의
  `attachDatabasePool()`로 등록한 뒤 `PrismaPg` 어댑터에 전달하도록 변경했다.
  Vercel 서버리스 함수가 유휴 커넥션을 안전하게 정리하도록 돕는 Vercel 공식
  권장 패턴이며, `VERCEL_URL`이 없는 환경(로컬 개발 등)에서는 사실상 동작하지
  않아 항상 호출해도 안전하다.
- 실제 배포 절차(Supabase 프로젝트 생성, Vercel 환경변수, 프로덕션 마이그레이션,
  도메인 연결, Toss 테스트→운영 키 전환, 배포 후 점검)는
  [`docs/DEPLOYMENT.md`](./DEPLOYMENT.md)에 단계별로 정리했다.
- 실제 배포(Vercel/Supabase 계정 생성, 도메인 구매, PG 가맹 심사 등)는 이 환경에서
  대신 수행할 수 없는 운영자 고유의 절차이므로, 코드와 마이그레이션은 배포 가능한
  상태로 준비하고 절차를 문서화하는 것으로 마무리했다.

## PHASE 로드맵

| PHASE | 내용 | 상태 |
|---|---|---|
| 1 | 프로젝트 생성 (Next.js/TS/Tailwind, 폴더 구조, env) | ✅ 완료 |
| 2 | DB 설계 (Prisma schema, 로컬 마이그레이션 검증) | ✅ 완료 |
| 3 | 사주 계산 엔진 (lib/saju, lunar-javascript 기반) | ✅ 완료 |
| 4 | 무료 결과 화면 (/saju, /saju/free/[id]) | ✅ 완료 |
| 5 | AI 분석 (lib/ai, OpenAI Responses API) | ✅ 완료 |
| 6 | 결제 (Toss 연동, /api/orders, /checkout, /payment/fail) | ✅ 완료 |
| 7 | 결제 검증 (confirmOrder, webhook, refundOrder) | ✅ 완료 |
| 8 | 유료 결과 화면 (/result/[orderId], 결과 공유) | ✅ 완료 |
| 9 | 관리자 페이지 (/admin, 대시보드, 주문검색/환불) | ✅ 완료 |
| 10 | SEO (metadata/OG/sitemap/robots/JSON-LD, 약관 페이지) | ✅ 완료 |
| 11 | 배포 준비 (docs/DEPLOYMENT.md, Vercel 커넥션 풀 대응) | ✅ 완료 (실 배포는 운영자 몫) |
