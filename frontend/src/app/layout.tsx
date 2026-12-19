import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: { default: "ProofPath AI", template: "%s · ProofPath AI" },
  description: "Learn it. Build it. Prove it. Evidence-based career development for data and software roles.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f7f8fa" },
    { media: "(prefers-color-scheme: dark)", color: "#0e1116" },
  ],
};

// Applies the saved theme, language and direction before first paint to avoid a flash of the wrong layout.
const boot = `(function(){try{var d=document.documentElement;var t=localStorage.getItem('pp_theme')||'system';
var dark=t==='dark'||(t==='system'&&matchMedia('(prefers-color-scheme: dark)').matches);if(dark)d.classList.add('dark');
var l=localStorage.getItem('pp_locale');if(l&&/^(en|ur|ar|es|fr|hi|de)$/.test(l)){d.lang=l;d.dir=(l==='ar'||l==='ur')?'rtl':'ltr';}}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" dir="ltr" className="h-full antialiased" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: boot }} />
      </head>
      <body className="min-h-full flex flex-col">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
