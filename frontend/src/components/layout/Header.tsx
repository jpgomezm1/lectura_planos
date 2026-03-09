"use client";

import { usePathname } from "next/navigation";
import Link from "next/link";

export default function Header() {
  const pathname = usePathname();
  const isResults = pathname.startsWith("/results");

  return (
    <header className="bg-steel-900 text-white border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <svg
            className="w-8 h-8 text-steel-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4"
            />
          </svg>
          <div className="flex items-center gap-2">
            <Link href="/" className="hover:opacity-80 transition-opacity">
              <h1 className="text-lg font-semibold tracking-tight">
                Steel Takeoff
              </h1>
            </Link>
            {isResults && (
              <>
                <svg className="w-4 h-4 text-white/30" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
                </svg>
                <span className="text-sm text-white/60">Results</span>
              </>
            )}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <p className="text-xs text-white/40 hidden sm:block">
            Structural Steel Quantity Extraction
          </p>
          {isResults && (
            <Link
              href="/"
              className="text-xs text-white/60 hover:text-white border border-white/20 hover:border-white/40 px-3 py-1.5 rounded-lg transition-colors active:scale-[0.98]"
            >
              New Takeoff
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
