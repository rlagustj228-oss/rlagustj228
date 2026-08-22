# 사주톡 (SajuTalk)

생년월일과 출생시간을 입력하면 무료로 핵심 사주 키워드를 보여주고,
1,900원 결제 후 AI가 작성한 상세 사주 분석을 제공하는 서비스입니다.

전체 아키텍처, DB ERD, API 목록, 결제 검증 구조 등은
[`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)를 참고하세요.
사주 계산 기준은 [`docs/SAJU_RULES.md`](./docs/SAJU_RULES.md)에 명시합니다.

## 기술 스택

- **Frontend**: Next.js (App Router) + TypeScript + Tailwind CSS
- **Backend**: Next.js Route Handlers
- **Database**: PostgreSQL (Supabase 예정) + Prisma
- **Payment**: Toss Payments
- **AI**: OpenAI API
- **Deployment**: Vercel

## 폴더 구조

```
app/          라우트 & 페이지
components/   UI 컴포넌트
lib/          사주 계산 엔진 / AI / 결제 클라이언트 / Prisma 등 서버 로직
prisma/       Prisma schema & migration
public/       정적 파일
types/        공유 타입 정의
utils/        범용 유틸리티
docs/         설계 문서
```

## 로컬 개발 시작하기

```bash
npm install
cp .env.example .env   # DATABASE_URL 등 값 채우기
npm run db:migrate     # 로컬/Supabase PostgreSQL에 스키마 적용
npm run db:seed        # 상품(1,900원 AI 사주 상세 분석) 시드
npm run admin:create -- admin@example.com <비밀번호>   # 최초 관리자 계정 생성
npm run dev
npm run test            # 사주 계산 엔진 등 단위 테스트 (Vitest)
```

http://localhost:3000 에서 확인합니다.

### DB 관련 스크립트

| 명령어 | 설명 |
|---|---|
| `npm run db:generate` | Prisma Client 재생성 (`generated/prisma`) |
| `npm run db:migrate` | 로컬 개발 DB에 마이그레이션 생성/적용 |
| `npm run db:deploy` | 운영 DB에 마이그레이션 적용 (배포용) |
| `npm run db:studio` | Prisma Studio로 데이터 확인 |
| `npm run db:seed` | 기본 상품(`SAJU_DETAIL`, 1,900원) 시드 |

Prisma 7의 구조 변경(driver adapter, 커스텀 Client output, `prisma.config.ts`)에
대한 설명은 [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md#prisma-7-관련-구조-결정-중요)를 참고하세요.

## 환경변수

`.env.example` 참고. 실제 비밀 값은 `.env`(git 추적 제외)에만 작성하고,
절대 커밋하지 않습니다.

## 개발 진행 방식

이 프로젝트는 PHASE 단위로 진행합니다. 진행 상태는
[`docs/ARCHITECTURE.md`의 로드맵 표](./docs/ARCHITECTURE.md#phase-로드맵)에서
확인할 수 있습니다.

- **PHASE 1 — 프로젝트 생성**: ✅ 완료 (Next.js/TypeScript/Tailwind 스캐폴딩,
  폴더 구조, `.env.example`, 브랜드 랜딩 페이지)
- **PHASE 2 — DB 설계**: ✅ 완료 (Prisma 7 schema, 로컬 PostgreSQL에 마이그레이션 및
  시드 검증 완료)
- **PHASE 3 — 사주 계산 엔진**: ✅ 완료 (`lib/saju`, `lunar-javascript` 기반, 계산 기준은
  [`docs/SAJU_RULES.md`](./docs/SAJU_RULES.md), `npm run test`로 검증)
- **PHASE 4 — 무료 결과 화면**: ✅ 완료 (`/saju` 입력 폼, `/saju/free/[id]` 결과 페이지,
  익명 세션 기반 접근 제어)
- **PHASE 5 — AI 분석**: ✅ 완료 (`lib/ai`, OpenAI Responses API + Structured
  Outputs, DB 저장은 PHASE 7에서 연결)
- **PHASE 6 — 결제(Toss 연동)**: ✅ 완료 (`/api/orders`, `/checkout/[id]`,
  `/payment/fail`. 서버가 금액을 확정하고 클라이언트가 보낸 금액은 애초에 받지 않음을
  실제 요청으로 확인)
- **PHASE 7 — 결제 검증**: ✅ 완료 (`confirmOrder` 3중 검증, `/payment/success`,
  webhook, `refundOrder`. 실제 DB로 정상승인/중복호출/금액조작/승인실패 시나리오 검증)
- **PHASE 8 — 유료 결과 화면**: ✅ 완료 (`/result/[orderId]`, 미결제/타인 세션 차단을
  실제 요청으로 확인, 결과 공유 버튼)
- **PHASE 9 — 관리자 페이지**: ✅ 완료 (`/admin` 로그인, `/admin/dashboard`,
  `/admin/orders`, 환불. `npm run admin:create`로 최초 계정 생성, 실제 로그인/
  권한 차단/환불 시나리오를 HTTP + 단위 테스트로 검증)
- **PHASE 10 — SEO**: ✅ 완료 (metadata/Open Graph 이미지/sitemap/robots/JSON-LD,
  이용약관·개인정보처리방침·환불정책 페이지)
- **PHASE 11 — 배포 준비**: ✅ 완료 (Vercel 커넥션 풀 대응(`attachDatabasePool`),
  [`docs/DEPLOYMENT.md`](./docs/DEPLOYMENT.md)에 Supabase/Vercel/도메인/Toss 실전
  전환 단계별 절차 정리. 실제 계정 생성·PG 가맹 심사·도메인 구매는 운영자가 직접
  진행해야 하는 절차입니다)

## 배포

실제 배포(Vercel + Supabase) 절차는 [`docs/DEPLOYMENT.md`](./docs/DEPLOYMENT.md)를
참고하세요.
