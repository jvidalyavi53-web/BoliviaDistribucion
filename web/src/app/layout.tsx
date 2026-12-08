import type { Metadata } from "next";
import Marco from "@/componentes/Marco";
import { ProveedorSesion } from "@/lib/sesion";
import "./globals.css";

export const metadata: Metadata = {
  title: "BoliviaDistribución · SGBDD de 6 nodos",
  description: "Sistema de base de datos distribuida de una empresa ficticia de logística (UAGRM FICCT, INF212).",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es">
      <body>
        <ProveedorSesion>
          <Marco>{children}</Marco>
        </ProveedorSesion>
      </body>
    </html>
  );
}
