import { GeistSans } from "geist/font/sans";
import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";
import "./workspace.css";
import "./sales.css";
export const metadata = {
  title: "Fieldatlas · Market intelligence",
  description: "Territory intelligence for healthcare sales",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={GeistSans.className}>
      <body>{children}</body>
    </html>
  );
}
