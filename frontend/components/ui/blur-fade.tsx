"use client";

import React from "react";
import { cn } from "@/lib/utils";

interface BlurFadeProps extends React.HTMLAttributes<HTMLDivElement> {
  delay?: number;
  duration?: number;
}

/** Blur-fade entrance wrapper (magic-ui). */
export function BlurFade({ children, delay = 0, duration = 0.7, className, style, ...props }: BlurFadeProps) {
  return (
    <div
      className={cn("blur-fade", className)}
      style={{ animationDelay: `${delay}s`, animationDuration: `${duration}s`, ...style }}
      {...props}
    >
      {children}
    </div>
  );
}
