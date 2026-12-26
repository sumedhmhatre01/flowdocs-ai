"use strict";

/* ==========================================
   FlowDocs AI - Feature Animations
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  if (
    typeof window.gsap === "undefined" ||
    typeof window.ScrollTrigger === "undefined"
  ) {
    return;
  }

  const cards = document.querySelectorAll(".feature-card");

  if (!cards.length) {
    return;
  }

  const media = gsap.matchMedia();

  media.add("(prefers-reduced-motion: no-preference)", () => {
    gsap.set(cards, {
      opacity: 0,
      y: 35,
    });

    ScrollTrigger.batch(cards, {
      start: "top 92%",

      once: true,

      interval: 0.15,

      batchMax: 3,

      onEnter: (batch) => {
        gsap.to(batch, {
          opacity: 1,

          y: 0,

          duration: 0.75,

          stagger: 0.14,

          ease: "power3.out",

          clearProps: "transform,opacity",

          overwrite: true,
        });
      },
    });
  });
});
