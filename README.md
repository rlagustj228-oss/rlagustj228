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
cp .env.example .env   # 값 채우기 (PHASE 2 이후부터 필요)
npm run dev
```

http://localhost:3000 에서 확인합니다.

## 환경변수

`.env.example` 참고. 실제 비밀 값은 `.env`(git 추적 제외)에만 작성하고,
절대 커밋하지 않습니다.

## 개발 진행 방식

이 프로젝트는 PHASE 단위로 진행합니다. 진행 상태는
[`docs/ARCHITECTURE.md`의 로드맵 표](./docs/ARCHITECTURE.md#phase-로드맵)에서
확인할 수 있습니다.

- **PHASE 1 — 프로젝트 생성**: ✅ 완료 (Next.js/TypeScript/Tailwind 스캐폴딩,
  폴더 구조, `.env.example`, 브랜드 랜딩 페이지)
- **PHASE 2 — DB 설계**: 다음 단계
