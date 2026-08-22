import { ImageResponse } from "next/og";

export const alt = "사주톡 - 생년월일로 알아보는 나만의 사주";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function Image() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          background: "linear-gradient(135deg, #eef2ff 0%, #ffffff 60%)",
          fontFamily: "sans-serif",
        }}
      >
        <div
          style={{
            display: "flex",
            padding: "10px 28px",
            borderRadius: 999,
            background: "#e0e7ff",
            color: "#4338ca",
            fontSize: 32,
            fontWeight: 600,
            marginBottom: 32,
          }}
        >
          사주톡
        </div>
        <div
          style={{
            display: "flex",
            fontSize: 64,
            fontWeight: 700,
            color: "#18181b",
            textAlign: "center",
          }}
        >
          생년월일로 알아보는 나만의 사주
        </div>
        <div style={{ display: "flex", fontSize: 32, color: "#71717a", marginTop: 24 }}>
          복잡한 명리학을 쉽게 풀어드려요
        </div>
      </div>
    ),
    { ...size },
  );
}
