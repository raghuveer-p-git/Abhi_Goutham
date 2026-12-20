/**
 * Core UI interactions: Theme switcher, Sidebar drawer, Toasts, Counters, Search suggestions
 */
(function () {
  const html = document.documentElement;
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

  window.EPCS = {
    csrfToken,
    showToast: function (message, variant) {
      const container = document.getElementById("epcs-toast-container");
      if (!container) return;
      const colorMap = {
        success: "text-bg-success",
        danger: "text-bg-danger",
        warning: "text-bg-warning",
        info: "text-bg-primary",
      };
      const el = document.createElement("div");
      el.className = `toast align-items-center ${colorMap[variant] || "text-bg-primary"} border-0 show mb-2`;
      el.setAttribute("role", "alert");
      el.innerHTML = `
        <div class="d-flex">
          <div class="toast-body">${message}</div>
          <button type="button" class="btn-close btn-close-white me-2 m-auto" aria-label="Close"></button>
        </div>
      `;
      el.querySelector(".btn-close").addEventListener("click", () => el.remove());
      container.appendChild(el);
      setTimeout(() => el.remove(), 4200);
    },
  };

  // Sync localStorage theme preference on load
  const savedTheme = localStorage.getItem("epcs_theme");
  if (savedTheme === "dark" || savedTheme === "light") {
    html.setAttribute("data-theme", savedTheme);
  }
  const savedWater = localStorage.getItem("epcs_water_effect");
  if (savedWater === "on" || savedWater === "off") {
    html.setAttribute("data-water-effect", savedWater);
  }

  function updateThemeButtonIcon() {
    const btn = document.getElementById("theme-toggle-btn");
    if (!btn) return;
    const isDark = html.getAttribute("data-theme") === "dark";
    btn.innerHTML = isDark
      ? '<i class="bi bi-sun-fill text-warning"></i><span class="d-none d-md-inline ms-1">Light</span>'
      : '<i class="bi bi-moon-stars-fill"></i><span class="d-none d-md-inline ms-1">Dark</span>';
  }

  function updateWaterButtonState() {
    const btn = document.getElementById("water-toggle-btn");
    if (!btn) return;
    const isOn = html.getAttribute("data-water-effect") !== "off";
    btn.classList.toggle("active", isOn);
    btn.title = isOn ? "Water Ripple Effect: On" : "Water Ripple Effect: Off";
  }

  updateThemeButtonIcon();
  updateWaterButtonState();

  const themeToggleBtn = document.getElementById("theme-toggle-btn");
  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", function () {
      const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
      html.setAttribute("data-theme", next);
      localStorage.setItem("epcs_theme", next);
      updateThemeButtonIcon();
      window.dispatchEvent(new CustomEvent("epcs:theme-changed", { detail: { theme: next } }));
      if (csrfToken) {
        fetch("/api/settings/preferences", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
          body: JSON.stringify({ theme: next }),
        }).catch(() => {});
      }
    });
  }

  const waterToggleBtn = document.getElementById("water-toggle-btn");
  if (waterToggleBtn) {
    waterToggleBtn.addEventListener("click", function () {
      const isOff = html.getAttribute("data-water-effect") === "off";
      const next = isOff ? "on" : "off";
      html.setAttribute("data-water-effect", next);
      localStorage.setItem("epcs_water_effect", next);
      updateWaterButtonState();
      if (window.EPCSWater) window.EPCSWater.refresh();
      if (csrfToken) {
        fetch("/api/settings/preferences", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
          body: JSON.stringify({ water_effect: next === "on" }),
        }).catch(() => {});
      }
    });
  }

  // Responsive sidebar toggle
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const mobileMenuBtn = document.getElementById("mobile-menu-btn");

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("open");
  }

  if (mobileMenuBtn && sidebar) {
    mobileMenuBtn.addEventListener("click", function () {
      sidebar.classList.toggle("open");
      if (backdrop) backdrop.classList.toggle("open");
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", closeSidebar);
  }

  // IntersectionObserver section reveal
  const revealEls = document.querySelectorAll(".reveal-section");
  if ("IntersectionObserver" in window && revealEls.length) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08 }
    );
    revealEls.forEach((el) => observer.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add("is-visible"));
  }

  // Animated KPI number counters
  document.querySelectorAll("[data-counter]").forEach((el) => {
    const target = parseFloat(el.getAttribute("data-counter")) || 0;
    const suffix = el.getAttribute("data-suffix") || "";
    const isFloat = String(el.getAttribute("data-counter")).includes(".");
    const duration = 650;
    const start = performance.now();

    function step(now) {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = target * eased;
      el.textContent = (isFloat ? current.toFixed(1) : Math.round(current)) + suffix;
      if (progress < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  });

  // Topbar Global Employee Search Suggestions
  const globalSearchInput = document.getElementById("global-employee-search");
  const suggestDropdown = document.getElementById("global-search-suggestions");
  if (globalSearchInput && suggestDropdown) {
    let debounceTimer = null;
    globalSearchInput.addEventListener("input", function () {
      const q = this.value.trim();
      clearTimeout(debounceTimer);
      if (q.length < 2) {
        suggestDropdown.style.display = "none";
        suggestDropdown.innerHTML = "";
        return;
      }
      debounceTimer = setTimeout(async () => {
        try {
          const res = await fetch(`/api/employees?search=${encodeURIComponent(q)}`);
          if (!res.ok) return;
          const data = await res.json();
          const list = (data.employees || []).slice(0, 6);
          if (!list.length) {
            suggestDropdown.innerHTML = '<div class="p-3 text-muted small">No matching employees found.</div>';
          } else {
            suggestDropdown.innerHTML = list
              .map(
                (emp) => `
                  <a href="/employees/${emp.id}" class="search-suggest-item">
                    <div>
                      <div class="fw-semibold">${emp.name}</div>
                      <div class="small text-muted">${emp.employee_code} · ${emp.department}</div>
                    </div>
                    <span class="badge bg-primary-subtle text-primary">${emp.latest_category || "Pending"}</span>
                  </a>
                `
              )
              .join("");
          }
          suggestDropdown.style.display = "block";
        } catch (_) {}
      }, 220);
    });

    document.addEventListener("click", function (e) {
      if (!globalSearchInput.contains(e.target) && !suggestDropdown.contains(e.target)) {
        suggestDropdown.style.display = "none";
      }
    });
  }
})();
