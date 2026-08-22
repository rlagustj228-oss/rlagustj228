import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const appUrl = process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000";

const title = "사주톡 | 생년월일로 알아보는 나만의 사주";
const description =
  "복잡한 명리학을 쉽게 풀어드려요. 무료로 내 사주 핵심 키워드와 오행을 확인하고, 1,900원으로 AI 상세 사주 분석을 받아보세요.";

export const metadata: Metadata = {
  metadataBase: new URL(appUrl),
  title: { default: title, template: "%s | 사주톡" },
  description,
  keywords: [
    "무료 사주",
    "무료 사주풀이",
    "사주풀이",
    "사주",
    "2027년 운세",
    "신년운세",
    "재물운",
    "연애운",
    "직업운",
    "사주 궁합",
  ],
  openGraph: {
    type: "website",
    locale: "ko_KR",
    siteName: "사주톡",
    title,
    description,
    url: "/",
  },
  twitter: {
    card: "summary_large_image",
    title,
    description,
  },
};

const jsonLd = {
  "@context": "https://schema.org",
  "@type": "WebSite",
  name: "사주톡",
  url: appUrl,
  description,
  inLanguage: "ko-KR",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="ko"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        {children}
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c"),
          }}
        />
      </body>
    </html>
  );
}
