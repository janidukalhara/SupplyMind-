import "@fontsource-variable/inter";
import "@fontsource-variable/manrope";
import "./globals.css";
export const metadata = {
  title: "SupplyMind AI · Operations",
  description:
    "Forecast demand, manage inventory and explore disruption scenarios.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
