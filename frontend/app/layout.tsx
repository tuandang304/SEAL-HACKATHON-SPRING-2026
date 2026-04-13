import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "MuaHo AI Agent",
  description: "Hệ thống hỗ trợ khách hàng logistics MuaHo.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body suppressHydrationWarning>
        <div className="site-shell">
          <header className="topbar">
            <div>
              <p className="eyebrow">MuaHo Logistics</p>
              <Link className="brand" href="/">
                AI Support Agent
              </Link>
            </div>

            <nav className="topnav" aria-label="Primary">
              <Link href="/">Chat</Link>
              <Link href="/monitor">Monitor</Link>
            </nav>
          </header>

          <main>{children}</main>
        </div>
      </body>
    </html>
  );
}
