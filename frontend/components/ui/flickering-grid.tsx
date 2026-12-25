"use client";

import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

interface FlickeringGridProps {
  className?: string;
  squareSize?: number;
  gridGap?: number;
  color?: string;
  maxOpacity?: number;
  flickerChance?: number;
}

/** Flickering grid background (magic-ui style, self-contained). */
export function FlickeringGrid({
  className,
  squareSize = 4,
  gridGap = 6,
  color = "rgb(16, 185, 129)",
  maxOpacity = 0.3,
  flickerChance = 0.1,
}: FlickeringGridProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let raf = 0;
    let cols = 0;
    let rows = 0;
    let opacities: Float32Array = new Float32Array(0);

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = canvas;
      if (w === 0 || h === 0) return;
      canvas.width = w;
      canvas.height = h;
      cols = Math.ceil(w / (squareSize + gridGap));
      rows = Math.ceil(h / (squareSize + gridGap));
      opacities = new Float32Array(cols * rows);
    };
    resize();
    window.addEventListener("resize", resize);

    const tick = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (let y = 0; y < rows; y++) {
        for (let x = 0; x < cols; x++) {
          const i = y * cols + x;
          if (Math.random() < flickerChance) {
            opacities[i] = Math.random() * maxOpacity;
          }
          opacities[i] *= 0.98;
          if (opacities[i] < 0.01) continue;
          ctx.fillStyle = color;
          ctx.globalAlpha = opacities[i];
          ctx.fillRect(x * (squareSize + gridGap), y * (squareSize + gridGap), squareSize, squareSize);
        }
      }
      ctx.globalAlpha = 1;
      raf = requestAnimationFrame(tick);
    };
    tick();
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, [squareSize, gridGap, color, maxOpacity, flickerChance]);

  return <canvas ref={canvasRef} className={cn("pointer-events-none absolute inset-0 h-full w-full", className)} aria-hidden />;
}
