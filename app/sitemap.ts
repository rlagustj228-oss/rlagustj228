import type { MetadataRoute } from "next";

const appUrl = process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000";

// 검색엔진에 공개해도 되는 정적 페이지만 포함한다. 사주 입력 결과, 결제, 관리자 등
// 개인화·비공개 페이지는 robots.ts에서도 별도로 차단한다.
export default function sitemap(): MetadataRoute.Sitemap {
  const staticPaths = ["", "/saju", "/terms", "/privacy", "/refund"];

  return staticPaths.map((path) => ({
    url: `${appUrl}${path}`,
    lastModified: new Date(),
    changeFrequency: path === "" ? "weekly" : "monthly",
    priority: path === "" ? 1 : 0.6,
  }));
}
