import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ファイルデスク（試作）",
  description: "Excel などのファイル作業を、手元で動かす AI に頼む",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ja">
      <body>{children}</body>
    </html>
  );
}
