import type { ReactNode } from "react";
import "./globals.css";
import { Providers } from "./providers";
export const metadata = { title: "SENTINEL", description: "Regression-gating control plane for AI agents" };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (<html lang="en"><body><Providers>{children}</Providers></body></html>);
}
