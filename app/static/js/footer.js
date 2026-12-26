"use strict";

/* ==========================================
   FlowDocs AI - Footer Functionality
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  const backToTopButton = document.getElementById("back-to-top");

  if (!backToTopButton) {
    return;
  }

  backToTopButton.addEventListener("click", () => {
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;

    window.scrollTo({
      top: 0,

      left: 0,

      behavior: reducedMotion ? "instant" : "smooth",
    });
  });
});
