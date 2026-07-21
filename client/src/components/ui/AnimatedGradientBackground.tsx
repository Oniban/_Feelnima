"use client";

import React, { useEffect, useRef } from "react";

interface AnimatedGradientBackgroundProps {
  className?: string;
  children?: React.ReactNode;
}

export function AnimatedGradientBackground({
  className = "",
  children,
}: AnimatedGradientBackgroundProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animationFrameId: number;
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const handleResize = () => {
      if (!canvas) return;
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };

    window.addEventListener("resize", handleResize);

    // Define gradient orb points
    const orbs = [
      { x: width * 0.2, y: height * 0.3, radius: 450, color: "rgba(139, 92, 246, 0.25)", vx: 0.4, vy: 0.3 }, // Purple
      { x: width * 0.8, y: height * 0.2, radius: 500, color: "rgba(236, 72, 153, 0.20)", vx: -0.3, vy: 0.4 }, // Pink/Rose
      { x: width * 0.5, y: height * 0.8, radius: 550, color: "rgba(99, 102, 241, 0.22)", vx: 0.3, vy: -0.3 }, // Indigo
      { x: width * 0.1, y: height * 0.7, radius: 400, color: "rgba(45, 212, 191, 0.15)", vx: 0.2, vy: -0.4 }, // Teal
      { x: width * 0.85, y: height * 0.75, radius: 420, color: "rgba(168, 85, 247, 0.18)", vx: -0.4, vy: -0.2 }, // Violet
    ];

    let time = 0;

    const render = () => {
      time += 0.005;

      // Dark background fill
      ctx.fillStyle = "#07090e";
      ctx.fillRect(0, 0, width, height);

      // Render flowing orbs with radial gradients
      orbs.forEach((orb, i) => {
        // Move orbs gently
        orb.x += Math.sin(time + i) * 0.8 + orb.vx;
        orb.y += Math.cos(time + i * 1.5) * 0.8 + orb.vy;

        // Bounce off bounds
        if (orb.x < -100 || orb.x > width + 100) orb.vx *= -1;
        if (orb.y < -100 || orb.y > height + 100) orb.vy *= -1;

        const radial = ctx.createRadialGradient(
          orb.x,
          orb.y,
          0,
          orb.x,
          orb.y,
          orb.radius
        );

        radial.addColorStop(0, orb.color);
        radial.addColorStop(0.6, orb.color.replace(/[\d.]+\)$/, "0.08)"));
        radial.addColorStop(1, "rgba(7, 9, 14, 0)");

        ctx.fillStyle = radial;
        ctx.beginPath();
        ctx.arc(orb.x, orb.y, orb.radius, 0, Math.PI * 2);
        ctx.fill();
      });

      animationFrameId = requestAnimationFrame(render);
    };

    render();

    return () => {
      window.removeEventListener("resize", handleResize);
      cancelAnimationFrame(animationFrameId);
    };
  }, []);

  return (
    <div className={`relative min-h-screen w-full overflow-hidden bg-[#07090e] ${className}`}>
      <canvas
        ref={canvasRef}
        className="pointer-events-none fixed inset-0 z-0 h-full w-full opacity-90 transition-opacity duration-1000"
      />
      {/* Subtle Grid Overlay */}
      <div 
        className="pointer-events-none fixed inset-0 z-0 opacity-[0.03]"
        style={{
          backgroundImage: `radial-gradient(rgba(255, 255, 255, 0.4) 1px, transparent 1px)`,
          backgroundSize: "32px 32px",
        }}
      />
      <div className="relative z-10">{children}</div>
    </div>
  );
}
