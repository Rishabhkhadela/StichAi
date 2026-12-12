import "@fontsource-variable/inter";
import "@fontsource-variable/manrope";
import "./style.css";
export const metadata = {
  title: "StitchAI Studio · Embroidery workspace",
  description: "Turn clean logos into inspectable embroidery designs.",
  robots: { index: false, follow: false },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
