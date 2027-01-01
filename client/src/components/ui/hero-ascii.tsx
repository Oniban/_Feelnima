'use client';

import React from 'react';
import VitruvianBackground from './vitruvian-background';

interface HeroAsciiProps {
  title?: string;
  subtitle?: string;
  description?: string;
  children?: React.ReactNode;
  onGetStarted?: () => void;
  onLearnMore?: () => void;
  showVitruvianMan?: boolean;
}

export default function HeroAscii({
  title = "PERFECT PROPORTIONS",
  subtitle = "FEELNIMA AI",
  description = "Where emotion meets cinematic geometry — Dual-Engine recommendation framework.",
  children,
  onGetStarted,
  onLearnMore,
  showVitruvianMan = true,
}: HeroAsciiProps) {
  return (
    <div className="relative min-h-screen overflow-hidden bg-black text-white font-mono">
      {showVitruvianMan && <VitruvianBackground />}

      {/* Mobile stars background - replaces Vitruvian on small screens */}
      <div className="absolute inset-0 w-full h-full lg:hidden stars-bg pointer-events-none"></div>

      {/* Top Header / Simple Navbar */}
      <div className="absolute top-0 left-0 right-0 z-20 border-b border-white/20 bg-black/70 backdrop-blur-md">
        <div className="container mx-auto px-4 lg:px-8 py-3.5 flex items-center justify-between">
          <div className="font-mono text-white text-xl lg:text-2xl font-bold tracking-widest">
            FEELNIMA
          </div>
        </div>
      </div>

      {/* Corner Frame Accents */}
      <div className="absolute top-0 left-0 w-8 h-8 lg:w-12 lg:h-12 border-t-2 border-l-2 border-white/40 z-20 pointer-events-none"></div>
      <div className="absolute top-0 right-0 w-8 h-8 lg:w-12 lg:h-12 border-t-2 border-r-2 border-white/40 z-20 pointer-events-none"></div>
      <div className="absolute bottom-0 left-0 w-8 h-8 lg:w-12 lg:h-12 border-b-2 border-l-2 border-white/40 z-20 pointer-events-none"></div>
      <div className="absolute bottom-0 right-0 w-8 h-8 lg:w-12 lg:h-12 border-b-2 border-r-2 border-white/40 z-20 pointer-events-none"></div>

      {/* Main Content Area */}
      <div className="relative z-10 flex min-h-screen flex-col justify-center pt-20 sm:pt-24 pb-8 sm:pb-16">
        <div className="container mx-auto px-4 sm:px-6 lg:px-12 flex flex-col">
          {children ? children : (
            <div className="max-w-xl relative">
              <div className="relative">
                <div className="hidden lg:block absolute -left-3 top-0 bottom-0 w-1 dither-pattern opacity-40"></div>
                <h1 className="text-3xl lg:text-5xl font-bold text-white mb-3 lg:mb-4 leading-tight font-mono tracking-wider">
                  {title}
                  <span className="block text-cyan-400 mt-1 lg:mt-2 text-2xl lg:text-4xl opacity-90">
                    {subtitle}
                  </span>
                </h1>
              </div>

              <div className="hidden lg:flex gap-1 mb-3 opacity-40">
                {Array.from({ length: 40 }).map((_, i) => (
                  <div key={i} className="w-0.5 h-0.5 bg-white rounded-full"></div>
                ))}
              </div>

              <p className="text-xs lg:text-base text-gray-300 mb-6 leading-relaxed font-mono opacity-80">
                {description}
              </p>

              <div className="flex flex-col lg:flex-row gap-3 lg:gap-4">
                {onGetStarted && (
                  <button 
                    onClick={onGetStarted}
                    className="relative px-6 py-3 bg-transparent text-white font-mono text-xs lg:text-sm border border-white hover:bg-white hover:text-black transition-all duration-200 group"
                  >
                    <span className="hidden lg:block absolute -top-1 -left-1 w-2 h-2 border-t border-l border-white opacity-0 group-hover:opacity-100 transition-opacity"></span>
                    <span className="hidden lg:block absolute -bottom-1 -right-1 w-2 h-2 border-b border-r border-white opacity-0 group-hover:opacity-100 transition-opacity"></span>
                    INITIALIZE SYSTEM
                  </button>
                )}
                {onLearnMore && (
                  <button 
                    onClick={onLearnMore}
                    className="relative px-6 py-3 bg-transparent border border-white/50 text-white/80 font-mono text-xs lg:text-sm hover:border-white hover:text-white transition-all duration-200"
                  >
                    LEARN MORE
                  </button>
                )}
              </div>
            </div>
          )}

        </div>
      </div>

      <style jsx>{`
        .dither-pattern {
          background-image: 
            repeating-linear-gradient(0deg, transparent 0px, transparent 1px, white 1px, white 2px),
            repeating-linear-gradient(90deg, transparent 0px, transparent 1px, white 1px, white 2px);
          background-size: 3px 3px;
        }
        
        .stars-bg {
          background-image: 
            radial-gradient(1px 1px at 20% 30%, white, transparent),
            radial-gradient(1px 1px at 60% 70%, white, transparent),
            radial-gradient(1px 1px at 50% 50%, white, transparent),
            radial-gradient(1px 1px at 80% 10%, white, transparent),
            radial-gradient(1px 1px at 90% 60%, white, transparent),
            radial-gradient(1px 1px at 33% 80%, white, transparent),
            radial-gradient(1px 1px at 15% 60%, white, transparent),
            radial-gradient(1px 1px at 70% 40%, white, transparent);
          background-size: 200% 200%, 180% 180%, 250% 250%, 220% 220%, 190% 190%, 240% 240%, 210% 210%, 230% 230%;
          background-position: 0% 0%, 40% 40%, 60% 60%, 20% 20%, 80% 80%, 30% 30%, 70% 70%, 50% 50%;
          opacity: 0.3;
        }
      `}</style>
    </div>
  );
}
