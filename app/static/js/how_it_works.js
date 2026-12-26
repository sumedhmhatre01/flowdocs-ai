"use strict";

/* ==========================================
   FlowDocs AI - Timeline Animations
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  if (
    typeof window.gsap === "undefined" ||
    typeof window.ScrollTrigger === "undefined"
  ) {
    return;
  }

  const steps = document.querySelectorAll(".how-step");

  if (!steps.length) {
    return;
  }

  const media = gsap.matchMedia();

  media.add("(prefers-reduced-motion: no-preference)", () => {
    gsap.set(steps, {
      opacity: 0,
      y: 30,
    });

    ScrollTrigger.batch(steps, {
      start: "top 92%",

      once: true,

      interval: 0.15,

      batchMax: 4,

      onEnter: (batch) => {
        gsap.to(batch, {
          opacity: 1,

          y: 0,

          duration: 0.8,

          stagger: 0.2,

          ease: "power3.out",

          clearProps: "transform,opacity",

          overwrite: true,
        });
      },
    });
  });
});
