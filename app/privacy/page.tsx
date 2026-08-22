import type { Metadata } from "next";
import { LegalLayout } from "@/components/legal/LegalLayout";

export const metadata: Metadata = {
  title: "개인정보처리방침",
  description: "사주톡 개인정보처리방침",
};

export default function PrivacyPage() {
  return (
    <LegalLayout title="개인정보처리방침" updatedAt="2026-08-22">
      <section>
        <p>
          사주톡(이하 &ldquo;회사&rdquo;)은 이용자의 개인정보를 중요하게 생각하며,
          「개인정보 보호법」 등 관련 법령을 준수합니다. 서비스는 회원가입 없이 이용할 수
          있도록 설계되어 있으며, 수집하는 개인정보를 최소화합니다.
        </p>
      </section>

      <section>
        <h2>1. 수집하는 개인정보 항목</h2>
        <ul>
          <li>사주 계산을 위한 정보: 성별, 양력/음력 여부, 생년월일, 출생시간(선택),
            출생국가·지역(선택), 이름(선택)</li>
          <li>결제 시: 주문번호, 결제금액, 결제수단 등 결제 처리에 필요한 정보(카드번호 등
            민감한 결제정보는 회사가 직접 저장하지 않으며, 토스페이먼츠가 처리합니다)</li>
          <li>서비스 이용 과정에서 자동으로 생성되는 익명 세션 식별자(쿠키)</li>
        </ul>
      </section>

      <section>
        <h2>2. 개인정보의 수집 및 이용 목적</h2>
        <ul>
          <li>사주 계산 및 AI 분석 결과 제공</li>
          <li>결제 처리 및 결제 관련 문의 대응</li>
          <li>부정 이용 방지 및 서비스 안정적 운영</li>
        </ul>
      </section>

      <section>
        <h2>3. 개인정보의 보유 및 이용 기간</h2>
        <p>
          수집한 정보는 서비스 제공 목적을 달성할 때까지 보유하며, 관련 법령(전자상거래
          등에서의 소비자보호에 관한 법률 등)에서 별도로 정한 기간이 있는 경우 해당 기간
          동안 보관합니다. 결제 관련 기록은 관련 법령에 따라 5년간 보관될 수 있습니다.
        </p>
      </section>

      <section>
        <h2>4. 개인정보의 제3자 제공 및 처리위탁</h2>
        <ul>
          <li>결제 처리: 토스페이먼츠(주) - 결제 승인·취소 처리 목적</li>
          <li>
            AI 분석: OpenAI - 사주 해석 문장 생성 목적. 이름·생년월일 등 원본 개인정보는
            전달하지 않고, 계산된 간지·오행 등 추상화된 데이터만 전달합니다.
          </li>
        </ul>
      </section>

      <section>
        <h2>5. 이용자의 권리</h2>
        <p>
          이용자는 언제든지 자신의 개인정보 처리 현황에 대해 열람, 정정, 삭제를 요청할 수
          있습니다. 아래 문의처로 연락해주시기 바랍니다.
        </p>
      </section>

      <section>
        <h2>6. 개인정보 보호책임자</h2>
        <p>문의: {process.env.ADMIN_EMAIL || "운영자 이메일(관리자 설정 필요)"}</p>
      </section>

      <section>
        <h2>부칙</h2>
        <p>이 방침은 2026년 8월 22일부터 적용됩니다.</p>
      </section>
    </LegalLayout>
  );
}
