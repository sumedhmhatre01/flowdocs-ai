"use strict";

/* ==========================================
   FlowDocs AI - Navbar Interactions
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  const navbar = document.getElementById("navbar");

  const menuToggle = document.getElementById("menuToggle");

  const navMenu = document.getElementById("navMenu");

  if (!navbar || !menuToggle || !navMenu) {
    return;
  }

  /* Navbar Scroll Effect */

  function updateNavbar() {
    navbar.classList.toggle("is-scrolled", window.scrollY > 10);
  }

  window.addEventListener("scroll", updateNavbar, { passive: true });

  updateNavbar();

  /* Mobile Menu */

  function setMenuState(isOpen) {
    navMenu.classList.toggle("is-open", isOpen);

    menuToggle.setAttribute("aria-expanded", String(isOpen));

    menuToggle.setAttribute(
      "aria-label",
      isOpen ? "Close navigation menu" : "Open navigation menu",
    );

    const icon = document.createElement("i");

    icon.setAttribute("data-lucide", isOpen ? "x" : "menu");

    menuToggle.replaceChildren(icon);

    if (window.lucide) {
      window.lucide.createIcons();
    } else {
      menuToggle.textContent = isOpen ? "✕" : "☰";
    }
  }

  /* Toggle Menu */

  menuToggle.addEventListener("click", () => {
    const isOpen = navMenu.classList.contains("is-open");

    setMenuState(!isOpen);
  });

  /* Close After Selecting Link */

  navMenu.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      if (navMenu.classList.contains("is-open")) {
        setMenuState(false);
      }
    });
  });

  /* Close On Outside Click */

  document.addEventListener("click", (event) => {
    if (
      navMenu.classList.contains("is-open") &&
      !navbar.contains(event.target)
    ) {
      setMenuState(false);
    }
  });

  /* Close With Escape Key */

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && navMenu.classList.contains("is-open")) {
      setMenuState(false);

      menuToggle.focus();
    }
  });

  /* Reset Menu On Desktop */

  const desktopView = window.matchMedia("(min-width: 901px)");

  desktopView.addEventListener("change", (event) => {
    if (event.matches) {
      setMenuState(false);
    }
  });

  /* Fallback When Icons Are Unavailable */

  if (!window.lucide) {
    menuToggle.textContent = "☰";
  }
});
