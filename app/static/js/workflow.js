"use strict";

/* ==========================================
   FlowDocs AI - Workflow Animations
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  if (
    typeof window.gsap === "undefined" ||
    typeof window.ScrollTrigger === "undefined"
  ) {
    return;
  }

  const workflow = document.querySelector(".workflow-diagram");

  if (!workflow) {
    return;
  }

  const outputCards = workflow.querySelectorAll(".output-card");

  if (!outputCards.length) {
    return;
  }

  const media = gsap.matchMedia();

  media.add("(prefers-reduced-motion: no-preference)", () => {
    gsap.from(outputCards, {
      opacity: 0,

      y: 24,

      duration: 0.7,

      stagger: 0.18,

      ease: "power3.out",

      clearProps: "transform,opacity",

      scrollTrigger: {
        trigger: ".workflow-outputs",

        start: "top 90%",

        once: true,
      },
    });
  });
});
