"use strict";

/* ==========================================
   FlowDocs AI - Main JavaScript
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  initializeIcons();

  initializeAnimations();
});

/* ==========================================
   1. Lucide Icons
   ========================================== */

function initializeIcons() {
  if (typeof window.lucide === "undefined") {
    console.error("Lucide Icons failed to load.");

    return;
  }

  window.lucide.createIcons();
}

/* ==========================================
   2. GSAP and ScrollTrigger
   ========================================== */

function initializeAnimations() {
  if (typeof window.gsap === "undefined") {
    console.error("GSAP failed to load.");

    return;
  }

  if (typeof window.ScrollTrigger === "undefined") {
    console.error("ScrollTrigger failed to load.");

    return;
  }

  gsap.registerPlugin(ScrollTrigger);

  initializeScrollAnimations();

  initializeAnimationRefresh();
}

/* ==========================================
   3. Responsive Scroll Reveal Animations
   ========================================== */

function initializeScrollAnimations() {
  const elements = document.querySelectorAll("[data-reveal]");

  if (!elements.length) {
    return;
  }

  const media = gsap.matchMedia();

  const cssEntranceAnimations = [
    "animate-fade-in",
    "animate-fade-up",
    "animate-fade-down",
    "animate-slide-left",
    "animate-slide-right",
    "animate-scale-in",
  ];

  media.add(
    {
      desktop: "(min-width: 769px)",
      mobile: "(max-width: 768px)",
      reducedMotion: "(prefers-reduced-motion: reduce)",
    },

    (context) => {
      const { mobile, reducedMotion } = context.conditions;

      if (reducedMotion) {
        return;
      }

      elements.forEach((element) => {
        /* Prevent duplicate entrance animations */

        const hasCSSAnimation = cssEntranceAnimations.some((className) =>
          element.classList.contains(className),
        );

        if (hasCSSAnimation) {
          return;
        }

        /* Scroll reveal animation */

        gsap.from(element, {
          opacity: 0,

          y: mobile ? 18 : 30,

          duration: mobile ? 0.55 : 0.8,

          ease: "power3.out",

          clearProps: "opacity,transform",

          scrollTrigger: {
            trigger: element,

            start: mobile ? "top 95%" : "top 90%",

            once: true,
          },
        });
      });
    },
  );
}

/* ==========================================
   4. Refresh Animation Positions
   ========================================== */

function initializeAnimationRefresh() {
  window.addEventListener(
    "load",

    () => {
      ScrollTrigger.refresh();
    },

    {
      once: true,
    },
  );

  /* Refresh after web fonts load */

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => {
      ScrollTrigger.refresh();
    });
  }
}
