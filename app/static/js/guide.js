"use strict";

/* ==========================================
   FlowDocs AI - User Guide Navigation
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  const sections = Array.from(document.querySelectorAll(".guide-section[id]"));

  const navigationLinks = Array.from(
    document.querySelectorAll(".guide-navigation a"),
  );

  if (!sections.length || !navigationLinks.length) {
    return;
  }

  let activeSection = null;
  let ticking = false;

  /* Update Active Navigation Link */

  function setActiveSection(sectionId) {
    if (activeSection === sectionId) {
      return;
    }

    activeSection = sectionId;

    navigationLinks.forEach((link) => {
      const isActive = link.getAttribute("href") === `#${sectionId}`;

      link.classList.toggle("is-active", isActive);

      if (isActive) {
        link.setAttribute("aria-current", "location");
      } else {
        link.removeAttribute("aria-current");
      }
    });
  }

  /* Detect Current Section */

  function updateActiveSection() {
    const navbarHeight =
      parseFloat(
        getComputedStyle(document.documentElement).getPropertyValue(
          "--navbar-height",
        ),
      ) || 80;

    const offset = navbarHeight + 60;

    let currentSection = sections[0];

    sections.forEach((section) => {
      const position = section.getBoundingClientRect().top;

      if (position <= offset) {
        currentSection = section;
      }
    });

    /* Detect Bottom of Page */

    const reachedBottom =
      window.innerHeight + window.scrollY >=
      document.documentElement.scrollHeight - 10;

    if (reachedBottom) {
      currentSection = sections[sections.length - 1];
    }

    setActiveSection(currentSection.id);
  }

  /* Optimized Scroll Handling */

  function handleScroll() {
    if (ticking) {
      return;
    }

    ticking = true;

    window.requestAnimationFrame(() => {
      updateActiveSection();

      ticking = false;
    });
  }

  /* Navigation Click Handling */

  navigationLinks.forEach((link) => {
    link.addEventListener("click", () => {
      const sectionId = link.getAttribute("href").substring(1);

      setActiveSection(sectionId);
    });
  });

  /* Event Listeners */

  window.addEventListener("scroll", handleScroll, { passive: true });

  window.addEventListener("resize", handleScroll);

  window.addEventListener("load", updateActiveSection);

  document.querySelectorAll(".guide-faq details").forEach((detail) => {
    detail.addEventListener("toggle", handleScroll);
  });

  /* Initial Highlight */

  updateActiveSection();
});
