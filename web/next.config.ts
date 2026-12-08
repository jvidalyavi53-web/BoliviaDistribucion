import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // No generar AGENTS.md (instrucciones para asistentes de IA) al ejecutar `next dev`
  agentRules: false,
  // Sin el indicador flotante de Next.js en desarrollo (aparece en las capturas y en la demostracion)
  devIndicators: false,
  experimental: {
    agentUpgrade: false,
    agentFeedback: false,
  },
};

export default nextConfig;
