"use client";

import { useEffect, useRef } from "react";
import "./VibeWaves.css";

interface EmotionTheme {
  colorStart: [number, number, number];
  colorEnd: [number, number, number];
  speed: number;
  amplitude: number;
}

const EMOTION_THEMES: Record<string, EmotionTheme> = {
  sadness: {
    colorStart: [205, 80, 50],
    colorEnd: [190, 90, 45],
    speed: 0.008,
    amplitude: 45,
  },
  joy: {
    colorStart: [42, 90, 60],
    colorEnd: [15, 95, 55],
    speed: 0.02,
    amplitude: 65,
  },
  anger: {
    colorStart: [350, 85, 50],
    colorEnd: [10, 90, 45],
    speed: 0.035,
    amplitude: 80,
  },
  fear: {
    colorStart: [275, 75, 45],
    colorEnd: [295, 80, 40],
    speed: 0.025,
    amplitude: 70,
  },
  disgust: {
    colorStart: [160, 65, 40],
    colorEnd: [130, 60, 35],
    speed: 0.009,
    amplitude: 40,
  },
  surprise: {
    colorStart: [185, 90, 45],
    colorEnd: [215, 90, 50],
    speed: 0.03,
    amplitude: 75,
  },
  neutral: {
    colorStart: [240, 10, 55],
    colorEnd: [230, 15, 40],
    speed: 0.006,
    amplitude: 30,
  },
  default: {
    colorStart: [260, 85, 70],
    colorEnd: [290, 75, 60],
    speed: 0.012,
    amplitude: 50,
  },
};

class Mote {
  x: number = 0;
  y: number = 0;
  size: number = 0;
  speedY: number = 0;
  speedX: number = 0;
  opacity: number = 0;
  fadeSpeed: number = 0;
  fadingIn: boolean = true;
  currentOpacity: number = 0;

  constructor(width: number, height: number) {
    this.reset(width, height, true);
  }

  reset(width: number, height: number, initial = false) {
    this.x = Math.random() * width;
    this.y = initial ? Math.random() * height : height + 15;
    this.size = Math.random() * 2.2 + 0.8;
    this.speedY = -(Math.random() * 0.3 + 0.1);
    this.speedX = Math.random() * 0.2 - 0.1;
    this.opacity = Math.random() * 0.35 + 0.05;
    this.fadeSpeed = Math.random() * 0.002 + 0.001;
    this.fadingIn = true;
    this.currentOpacity = initial ? this.opacity : 0;
  }

  update(width: number, height: number, speedMultiplier: number) {
    this.y += this.speedY * speedMultiplier;
    this.x += this.speedX * speedMultiplier;

    if (this.fadingIn) {
      this.currentOpacity += 0.01;
      if (this.currentOpacity >= this.opacity) {
        this.fadingIn = false;
      }
    }

    if (this.y < height * 0.25) {
      this.currentOpacity -= this.fadeSpeed;
    }

    if (this.y < -15 || this.x < -15 || this.x > width + 15 || this.currentOpacity <= 0) {
      this.reset(width, height);
    }
  }

  draw(ctx: CanvasRenderingContext2D, colorStart: [number, number, number]) {
    ctx.beginPath();
    ctx.arc(this.x, this.y, this.size, 0, Math.PI * 2);
    ctx.fillStyle = `hsla(${colorStart[0]}, ${colorStart[1]}%, ${colorStart[2]}%, ${this.currentOpacity})`;
    ctx.fill();
  }
}

export function VibeWaves({
  emotion,
  isLoading,
}: {
  emotion?: string;
  isLoading?: boolean;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef({
    phase: 0,
    colorStart: [...EMOTION_THEMES.default.colorStart] as [number, number, number],
    colorEnd: [...EMOTION_THEMES.default.colorEnd] as [number, number, number],
    speed: EMOTION_THEMES.default.speed,
    amplitude: EMOTION_THEMES.default.amplitude,
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animationId: number;
    const motes: Mote[] = [];
    const moteCount = 50;

    const resizeCanvas = () => {
      const dpr = window.devicePixelRatio || 1;
      canvas.width = window.innerWidth * dpr;
      canvas.height = window.innerHeight * dpr;
      canvas.style.width = `${window.innerWidth}px`;
      canvas.style.height = `${window.innerHeight}px`;
      ctx.scale(dpr, dpr);

      if (motes.length === 0) {
        for (let i = 0; i < moteCount; i++) {
          motes.push(new Mote(window.innerWidth, window.innerHeight));
        }
      }
    };

    window.addEventListener("resize", resizeCanvas);
    resizeCanvas();

    const draw = () => {
      const width = window.innerWidth;
      const height = window.innerHeight;
      ctx.clearRect(0, 0, width, height);

      const targetTheme = (emotion && EMOTION_THEMES[emotion]) || EMOTION_THEMES.default;
      const currentState = stateRef.current;

      const lerpFactor = 0.03;
      for (let i = 0; i < 3; i++) {
        currentState.colorStart[i] += (targetTheme.colorStart[i] - currentState.colorStart[i]) * lerpFactor;
        currentState.colorEnd[i] += (targetTheme.colorEnd[i] - currentState.colorEnd[i]) * lerpFactor;
      }

      const targetSpeed = isLoading ? targetTheme.speed * 2.5 : targetTheme.speed;
      const targetAmplitude = isLoading ? targetTheme.amplitude * 1.5 : targetTheme.amplitude;

      currentState.speed += (targetSpeed - currentState.speed) * lerpFactor;
      currentState.amplitude += (targetAmplitude - currentState.amplitude) * lerpFactor;
      currentState.phase += currentState.speed;

      const speedMultiplier = isLoading ? 2.5 : 1.0;
      motes.forEach((mote) => {
        mote.update(width, height, speedMultiplier);
        mote.draw(ctx, currentState.colorStart);
      });

      const drawWave = (waveIndex: number, opacity: number, frequencyMult: number, phaseOffset: number) => {
        ctx.beginPath();
        const baseHeight = height * 0.55;

        for (let x = 0; x <= width; x += 5) {
          const y =
            baseHeight +
            Math.sin(x * 0.002 * frequencyMult + currentState.phase + phaseOffset) *
              currentState.amplitude *
              (0.8 + 0.2 * Math.sin(currentState.phase * 0.5 + waveIndex)) +
            Math.cos(x * 0.005 + currentState.phase * 1.2 + waveIndex) * (currentState.amplitude * 0.3);

          if (x === 0) {
            ctx.moveTo(x, y);
          } else {
            ctx.lineTo(x, y);
          }
        }

        const gradient = ctx.createLinearGradient(0, 0, width, 0);
        gradient.addColorStop(
          0,
          `hsla(${currentState.colorStart[0]}, ${currentState.colorStart[1]}%, ${currentState.colorStart[2]}%, ${opacity})`
        );
        gradient.addColorStop(
          1,
          `hsla(${currentState.colorEnd[0]}, ${currentState.colorEnd[1]}%, ${currentState.colorEnd[2]}%, ${opacity})`
        );

        ctx.strokeStyle = gradient;
        ctx.lineWidth = 3.5 - waveIndex * 0.8;
        ctx.shadowBlur = 15;
        ctx.shadowColor = `hsla(${currentState.colorStart[0]}, ${currentState.colorStart[1]}%, ${currentState.colorStart[2]}%, 0.15)`;
        ctx.stroke();
      };

      drawWave(0, 0.25, 1.0, 0);
      drawWave(1, 0.18, 1.4, Math.PI / 3);
      drawWave(2, 0.12, 1.8, (2 * Math.PI) / 3);

      animationId = requestAnimationFrame(draw);
    };

    draw();

    return () => {
      window.removeEventListener("resize", resizeCanvas);
      cancelAnimationFrame(animationId);
    };
  }, [emotion, isLoading]);

  return <canvas ref={canvasRef} className="vibe-waves-canvas" />;
}

export default VibeWaves;
