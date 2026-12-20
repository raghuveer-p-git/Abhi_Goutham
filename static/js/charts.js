/**
 * Shared Chart.js configuration & theme-aware helpers
 */
window.EPCSCharts = (function () {
  function getThemeColors() {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    return {
      text: isDark ? "#cbd5e1" : "#334155",
      grid: isDark ? "rgba(148, 163, 184, 0.12)" : "rgba(15, 23, 42, 0.08)",
      tooltipBg: isDark ? "#0f172a" : "#1e293b",
      excellent: "#10b981",
      good: "#3b82f6",
      average: "#f59e0b",
      needsImprovement: "#ef4444",
      purple: "#8b5cf6",
    };
  }

  function baseOptions(extra) {
    const colors = getThemeColors();
    return Object.assign(
      {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            labels: {
              color: colors.text,
              usePointStyle: true,
              boxWidth: 8,
            },
          },
          tooltip: {
            backgroundColor: colors.tooltipBg,
            padding: 10,
            cornerRadius: 10,
          },
        },
        scales: {
          x: {
            ticks: { color: colors.text },
            grid: { color: colors.grid },
          },
          y: {
            ticks: { color: colors.text },
            grid: { color: colors.grid },
            beginAtZero: true,
          },
        },
      },
      extra || {}
    );
  }

  return {
    getThemeColors,
    baseOptions,
  };
})();
