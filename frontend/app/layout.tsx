import type { Metadata } from "next";
import { AuthGate } from "@/components/layout/auth-gate";
import { Sidebar } from "@/components/layout/sidebar";
import { EmpresaProvider } from "@/lib/empresa-context";
import "./globals.css";

export const metadata: Metadata = {
  title: "Balize",
  description: "Conciliação bancária e gestão financeira",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>
        <AuthGate>
          <EmpresaProvider>
            <div className="flex flex-col md:flex-row" style={{ background: "var(--cor-fundo)" }}>
              <Sidebar />
              <div className="min-h-screen min-w-0 flex-1">{children}</div>
            </div>
          </EmpresaProvider>
        </AuthGate>
      </body>
    </html>
  );
}
