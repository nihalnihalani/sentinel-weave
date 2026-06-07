import type { ReactNode } from "react";
import "./globals.css";
export const metadata = { title: "SENTINEL", description: "Regression-gating control plane for AI agents" };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (<html lang="en"><body>{children}</body></html>);
}
