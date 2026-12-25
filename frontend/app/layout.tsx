import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Microgrid Digital Twin — Solar + OT Security",
  description: "Live pandapower microgrid twin with Modbus OT attacks and detection.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body>{children}</body>
    </html>
  );
}
