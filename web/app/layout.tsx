import { GeistSans } from "geist/font/sans";
import localFont from "next/font/local";
import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";
import "./workspace.css";
import "./sales.css";
import "./shell.css";
import "./performance.css";
import "./overview.css";
import "./screens.css";
import "./agent.css";
const heading = localFont({
  src: "./fonts/InterTight-SemiBold.woff2",
  weight: "600",
  variable: "--font-heading",
});
// Runs before the first paint, so neither theme flashes the other one.
const boot = `try { if (localStorage.getItem("fieldatlas.theme") === "light") document.documentElement.dataset.theme = "light"; } catch {}`;
export const metadata = {
  title: "Fieldatlas · Market intelligence",
  description: "Territory intelligence for healthcare sales",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en"
      className={GeistSans.className + " " + heading.variable}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: boot }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
