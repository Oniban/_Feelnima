"use client";

import Script from "next/script";
import { useEffect, useState } from "react";

const POSTER = "/vitruvian-hero.webp";
const DESKTOP = "(min-width: 1024px)";
const UNICORN_SDK = "https://cdn.jsdelivr.net/gh/hiunicornstudio/unicornstudio.js@v1.4.33/dist/unicornStudio.umd.js";

interface UnicornScene {
  destroy(): void;
}

export default function VitruvianBackground() {
  const [animate, setAnimate] = useState(false);
  const [scriptReady, setScriptReady] = useState(false);
  const [sceneReady, setSceneReady] = useState(false);

  useEffect(() => {
    const media = window.matchMedia(`${DESKTOP} and (prefers-reduced-motion: no-preference)`);
    const update = () => {
      setAnimate(media.matches);
      if (!media.matches) setSceneReady(false);
    };
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    if (!animate || !scriptReady) return;
    const studio = (window as Window & {
      UnicornStudio?: { init(): Promise<UnicornScene[]> };
    }).UnicornStudio;
    if (!studio) return;

    let disposed = false;
    let scenes: UnicornScene[] = [];
    void studio.init().then((initialized) => {
      if (disposed) {
        initialized.forEach((scene) => scene.destroy());
        return;
      }
      scenes = initialized;
      setSceneReady(scenes.length > 0);
    }).catch((error) => {
      console.warn("Could not start the animated background.", error);
    });
    return () => {
      disposed = true;
      scenes.forEach((scene) => scene.destroy());
    };
  }, [animate, scriptReady]);

  return (
    <>
      <link rel="preload" as="image" href={POSTER} media={DESKTOP} fetchPriority="high" />
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 hidden overflow-hidden opacity-60 lg:block">
        <div
          className={`absolute inset-0 bg-cover transition-opacity duration-300 ${sceneReady ? "opacity-0" : "opacity-100"}`}
          style={{ backgroundImage: `url(${POSTER})`, backgroundPosition: "75% 52%" }}
        />
        {animate && (
          <>
            <div
              data-us-project="whwOGlfJ5Rz2rHaEUgHl"
              className={`scene absolute inset-0 overflow-hidden transition-opacity duration-300 ${sceneReady ? "opacity-100" : "opacity-0"}`}
            />
            <Script src={UNICORN_SDK} strategy="lazyOnload" onReady={() => setScriptReady(true)} />
          </>
        )}
      </div>
      <style jsx>{`
        .scene :global(canvas) {
          clip-path: inset(0 0 10% 0);
        }

        .scene :global(a[href*="unicorn"]),
        .scene :global(button[title*="unicorn"]),
        .scene :global(div[title*="Made with"]),
        .scene :global([class*="brand"]),
        .scene :global([class*="credit"]),
        .scene :global([class*="watermark"]) {
          display: none !important;
        }
      `}</style>
    </>
  );
}
