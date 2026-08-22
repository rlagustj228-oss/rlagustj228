# 배포 가이드 (PHASE 11)

이 문서는 사주톡을 **Vercel + Supabase**로 실제 배포하는 절차를 단계별로 설명한다.
코드/설정은 이 저장소 기준으로 이미 배포 가능한 상태이며(아래 "배포 전 자체 점검"
참고), 아래 단계 중 계정 생성·키 발급·도메인 연결 등은 **운영자가 직접 웹 콘솔에서
수행**해야 하는 부분이다.

## 0. 배포 전 자체 점검 (이미 완료됨, 참고용)

- `npm run lint`, `npm run test`, `npm run build`가 모두 통과한다.
- Prisma 스키마와 마이그레이션이 `prisma/migrations`에 커밋되어 있다.
- `.env`는 커밋되지 않으며, `.env.example`에 필요한 모든 환경변수가 나열되어 있다.

## 1. Supabase PostgreSQL 프로젝트 생성

1. [supabase.com](https://supabase.com)에서 새 프로젝트를 생성한다(리전은 한국과
   가까운 곳, 예: Northeast Asia 계열 권장).
2. 프로젝트 대시보드 → **Connect** 메뉴에서 연결 문자열 두 종류를 확인한다.
   - **Direct connection**(포트 5432): 마이그레이션 실행 전용. 서버리스 환경에서
     상시 연결로 쓰지 않는다.
   - **Transaction pooler (Supavisor)**(포트 6543): Vercel 서버리스 함수처럼
     짧고 많은 연결이 생기는 런타임에서 사용한다.
   - 정확한 문자열 형식은 Supabase 대시보드 값을 그대로 사용한다(리전/버전에 따라
     호스트명이 다를 수 있음).
3. 두 URL을 안전한 곳에 기록해 둔다. **Transaction pooler URL을 Vercel의
   `DATABASE_URL`로 사용**하고, **Direct URL은 마이그레이션을 실행할 때만
   임시로 사용**한다(아래 4번 참고).

## 2. GitHub 저장소 연결 및 Vercel 프로젝트 생성

1. 이 저장소를 GitHub에 push한다(이미 `claude/ai-saju-service-project-mqkdru`
   브랜치에 올라가 있다 — 배포 전 `main`(또는 운영 기본 브랜치)으로 머지한다).
2. [vercel.com](https://vercel.com) → **Add New Project** → 이 GitHub 저장소
   선택 → Framework Preset은 Next.js가 자동 감지된다. 별도 `vercel.json` 설정
   없이 기본값으로 충분하다.
3. **아직 Deploy를 누르지 않는다** — 먼저 3번의 환경변수를 등록한다(첫 빌드부터
   `DATABASE_URL` 등이 필요하다).

## 3. Vercel 환경변수 설정

Vercel 프로젝트 → **Settings → Environment Variables**에서 `.env.example`의
모든 항목을 등록한다(Production/Preview 환경 모두):

| 변수 | 값 |
|---|---|
| `DATABASE_URL` | Supabase **Transaction pooler** URL |
| `TOSS_SECRET_KEY` | 토스페이먼츠 시크릿 키 (처음엔 테스트 키) |
| `TOSS_CLIENT_KEY` | 토스페이먼츠 클라이언트 키 |
| `NEXT_PUBLIC_TOSS_CLIENT_KEY` | 위와 동일한 값(브라우저 노출용) |
| `OPENAI_API_KEY` | OpenAI API 키 |
| `OPENAI_MODEL` | 비워두면 `lib/ai/client.ts`의 기본값 사용 |
| `NEXT_PUBLIC_APP_URL` | 배포 도메인, 예: `https://sajutalk.example.com` |
| `ADMIN_EMAIL` | 운영자 문의 수신 이메일 |
| `ADMIN_SESSION_SECRET` | `openssl rand -base64 32`로 생성한 무작위 문자열 |

## 4. 프로덕션 DB 마이그레이션 적용

로컬 머신(또는 CI)에서, **Direct URL**을 사용해 한 번 실행한다(Vercel의
`DATABASE_URL` 값과는 다름에 주의):

```bash
DATABASE_URL="<Supabase Direct URL>" npx prisma migrate deploy
```

이 명령은 `prisma/migrations`에 커밋된 마이그레이션을 순서대로 적용한다.
`prisma migrate dev`(대화형, 새 마이그레이션 생성용)와 달리 `migrate deploy`는
운영 DB에 안전하게 쓰도록 설계된 명령이다.

## 5. 상품 시드 + 관리자 계정 생성

역시 로컬에서 Direct URL로 1회 실행한다.

```bash
DATABASE_URL="<Supabase Direct URL>" npm run db:seed
DATABASE_URL="<Supabase Direct URL>" npm run admin:create -- admin@example.com <강력한-비밀번호>
```

## 6. 첫 배포

Vercel에서 **Deploy**를 실행한다(또는 `main` 브랜치에 push하면 자동 배포된다).
빌드 로그에서 `postinstall`의 `prisma generate`가 정상적으로 실행되는지 확인한다.

## 7. 도메인 연결

1. Vercel 프로젝트 → **Settings → Domains** → 보유한 도메인 추가.
2. 도메인 등록기관(가비아, 후이즈 등)에서 Vercel이 안내하는 값으로 DNS 레코드를
   설정한다(A 레코드 또는 CNAME, Vercel 화면에 표시되는 값을 그대로 사용).
3. HTTPS 인증서는 Vercel이 자동으로 발급/갱신한다.
4. `NEXT_PUBLIC_APP_URL` 환경변수를 최종 도메인으로 갱신하고 재배포한다(success/
   fail 리다이렉트 URL, sitemap, OG 메타데이터가 이 값을 사용한다).

## 8. Toss Payments 테스트 → 실 운영 전환

`docs/ARCHITECTURE.md`의 "PG 실제 운영 전환" 절차를 따른다. 요약:

1. 테스트 키로 전체 결제 흐름(승인/실패/웹훅) 검증
2. `docs/ARCHITECTURE.md` 15번 항목대로 사업자 가입/심사, 정산계좌 등록 진행
   (**운영자가 직접 해야 하는 절차**, 코드로 대신할 수 없음)
3. 심사 통과 후 발급되는 실 운영 키로 Vercel 환경변수(`TOSS_SECRET_KEY`,
   `NEXT_PUBLIC_TOSS_CLIENT_KEY` 등)를 교체하고 재배포
4. 토스페이먼츠 개발자센터에서 웹훅 URL을
   `https://<도메인>/api/payments/webhook`으로 등록

## 9. 배포 후 점검 체크리스트

- [ ] `/` `/saju` `/terms` `/privacy` `/refund`가 정상 로드된다
- [ ] `/robots.txt`, `/sitemap.xml`이 올바른 도메인으로 생성된다
- [ ] 사주 입력 → 무료 결과 → 결제 → (테스트 결제) → 상세 결과까지 전체 흐름 확인
- [ ] `/admin`에 실제 관리자 계정으로 로그인되고, 대시보드 수치가 표시된다
- [ ] 관리자 페이지에서 테스트 주문을 환불해 정상 처리되는지 확인
- [ ] Toss 웹훅 URL 등록 및 테스트 이벤트 수신 확인
