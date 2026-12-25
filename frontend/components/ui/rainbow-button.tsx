"use client";

import React from "react";
import { cn } from "@/lib/utils";

interface RainbowButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  active?: boolean;
}

/** Primary action button with animated rainbow gradient (magic-ui). */
export function RainbowButton({ active, className, children, ...props }: RainbowButtonProps) {
  return (
    <button
      type="button"
      aria-pressed={active ?? false}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-full px-5 py-2 text-sm font-semibold text-white shadow-lg transition-transform hover:scale-[1.03] focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-emerald-400",
        active ? "rainbow-button-active" : "rainbow-button",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
