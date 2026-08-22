import type { Metadata } from "next";
import { LegalLayout } from "@/components/legal/LegalLayout";

export const metadata: Metadata = {
  title: "환불정책",
  description: "사주톡 환불정책",
};

export default function RefundPage() {
  return (
    <LegalLayout title="환불정책" updatedAt="2026-08-22">
      <section>
        <h2>1. 원칙</h2>
        <p>
          AI 사주 상세 분석은 결제 즉시 디지털 콘텐츠가 제공되는 서비스의 특성상,
          「전자상거래 등에서의 소비자보호에 관한 법률」이 정하는 청약철회 제한 사유(콘텐츠
          제공이 개시된 경우 등)가 적용될 수 있습니다. 다만 아래에 해당하는 경우에는
          환불을 진행합니다.
        </p>
      </section>

      <section>
        <h2>2. 환불이 가능한 경우</h2>
        <ul>
          <li>결제는 완료되었으나 시스템 오류로 상세 분석 결과가 제공되지 않은 경우</li>
          <li>중복 결제가 발생한 경우</li>
          <li>기타 회사의 귀책사유로 정상적인 서비스 제공이 불가능한 경우</li>
        </ul>
      </section>

      <section>
        <h2>3. 환불 절차</h2>
        <ol>
          <li>고객센터로 주문번호와 환불 사유를 문의합니다.</li>
          <li>관리자가 결제 및 서비스 제공 내역을 확인합니다.</li>
          <li>
            환불이 확정되면 토스페이먼츠 결제 취소 API를 통해 처리되며, 결제수단에 따라
            영업일 기준 3~7일 내 환불이 완료됩니다(카드사 사정에 따라 달라질 수 있습니다).
          </li>
        </ol>
      </section>

      <section>
        <h2>4. 환불이 제한될 수 있는 경우</h2>
        <p>
          상세 분석 결과가 정상적으로 제공되어 이용자가 이를 확인한 경우, 단순 변심에 의한
          환불은 제한될 수 있습니다.
        </p>
      </section>

      <section>
        <h2>5. 문의처</h2>
        <p>환불 관련 문의: {process.env.ADMIN_EMAIL || "운영자 이메일(관리자 설정 필요)"}</p>
      </section>

      <section>
        <h2>부칙</h2>
        <p>이 정책은 2026년 8월 22일부터 적용됩니다.</p>
      </section>
    </LegalLayout>
  );
}
