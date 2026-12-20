/**
 * Admin Dashboard: 6 Interactive DB-driven Chart.js Visualizations + Live Filters
 */
(function () {
  const dataEl = document.getElementById("dashboard-data-json");
  if (!dataEl) return;

  let currentData = JSON.parse(dataEl.textContent || "{}");
  const instances = {};

  function destroyChart(key) {
    if (instances[key]) {
      instances[key].destroy();
      instances[key] = null;
    }
  }

  function renderAllCharts(payload) {
    const c = window.EPCSCharts.getThemeColors();
    const charts = payload.charts || {};

    // 1. Employee Performance Distribution (Doughnut)
    const distCtx = document.getElementById("chartPerformanceDistribution");
    if (distCtx && charts.performance_distribution) {
      destroyChart("dist");
      instances.dist = new Chart(distCtx, {
        type: "doughnut",
        data: {
          labels: charts.performance_distribution.labels,
          datasets: [
            {
              data: charts.performance_distribution.values,
              backgroundColor: [c.excellent, c.good, c.average, c.needsImprovement],
              borderWidth: 2,
              borderColor: "transparent",
              hoverOffset: 8,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "66%",
          plugins: {
            legend: { position: "bottom", labels: { color: c.text, usePointStyle: true } },
          },
        },
      });
    }

    // 2. Attendance Overview Bar Chart (Department Averages)
    const attCtx = document.getElementById("chartAttendanceOverview");
    if (attCtx && charts.attendance_overview) {
      destroyChart("att");
      instances.att = new Chart(attCtx, {
        type: "bar",
        data: {
          labels: charts.attendance_overview.labels,
          datasets: [
            {
              label: "Avg Attendance (%)",
              data: charts.attendance_overview.values,
              backgroundColor: "rgba(59, 130, 246, 0.78)",
              borderRadius: 8,
            },
          ],
        },
        options: window.EPCSCharts.baseOptions({
          scales: {
            x: { ticks: { color: c.text }, grid: { display: false } },
            y: { ticks: { color: c.text }, grid: { color: c.grid }, min: 0, max: 100 },
          },
        }),
      });
    }

    // 3. Productivity vs Evaluation Comparison Chart
    const prodCtx = document.getElementById("chartProductivityComparison");
    if (prodCtx && charts.productivity_comparison) {
      destroyChart("prod");
      instances.prod = new Chart(prodCtx, {
        type: "bar",
        data: {
          labels: charts.productivity_comparison.labels,
          datasets: [
            {
              label: "Productivity (%)",
              data: charts.productivity_comparison.productivity,
              backgroundColor: "rgba(124, 58, 237, 0.78)",
              borderRadius: 6,
            },
            {
              label: "Evaluation Score",
              data: charts.productivity_comparison.evaluation,
              backgroundColor: "rgba(16, 185, 129, 0.75)",
              borderRadius: 6,
            },
          ],
        },
        options: window.EPCSCharts.baseOptions({
          scales: {
            x: { ticks: { color: c.text }, grid: { display: false } },
            y: { ticks: { color: c.text }, grid: { color: c.grid }, min: 0, max: 100 },
          },
        }),
      });
    }

    // 4. Department-wise Performance Chart (Stacked Bar)
    const deptCtx = document.getElementById("chartDepartmentPerformance");
    if (deptCtx && charts.department_performance) {
      destroyChart("dept");
      const dp = charts.department_performance;
      instances.dept = new Chart(deptCtx, {
        type: "bar",
        data: {
          labels: dp.labels,
          datasets: [
            { label: "Excellent", data: dp.excellent, backgroundColor: c.excellent, borderRadius: 4 },
            { label: "Good", data: dp.good, backgroundColor: c.good, borderRadius: 4 },
            { label: "Average", data: dp.average, backgroundColor: c.average, borderRadius: 4 },
            { label: "Needs Improvement", data: dp.needs_improvement, backgroundColor: c.needsImprovement, borderRadius: 4 },
          ],
        },
        options: window.EPCSCharts.baseOptions({
          scales: {
            x: { stacked: true, ticks: { color: c.text }, grid: { display: false } },
            y: { stacked: true, ticks: { color: c.text, stepSize: 1 }, grid: { color: c.grid }, beginAtZero: true },
          },
        }),
      });
    }

    // 5. Employee Performance Trend Line Chart
    const trendCtx = document.getElementById("chartPerformanceTrend");
    if (trendCtx && charts.performance_trend) {
      destroyChart("trend");
      const tr = charts.performance_trend;
      instances.trend = new Chart(trendCtx, {
        type: "line",
        data: {
          labels: tr.labels,
          datasets: [
            {
              label: "Evaluation Score",
              data: tr.evaluation,
              borderColor: c.purple,
              backgroundColor: "rgba(139, 92, 246, 0.14)",
              fill: true,
              tension: 0.35,
            },
            {
              label: "Productivity (%)",
              data: tr.productivity,
              borderColor: c.good,
              backgroundColor: "rgba(59, 130, 246, 0.08)",
              fill: false,
              tension: 0.35,
            },
            {
              label: "Attendance (%)",
              data: tr.attendance,
              borderColor: c.excellent,
              fill: false,
              tension: 0.35,
            },
          ],
        },
        options: window.EPCSCharts.baseOptions({
          scales: {
            x: { ticks: { color: c.text }, grid: { color: c.grid } },
            y: { ticks: { color: c.text }, grid: { color: c.grid }, min: 0, max: 100 },
          },
        }),
      });
    }

    // 6. Performance Category Distribution (All Prediction History Horizontal Bar)
    const catCtx = document.getElementById("chartCategoryDistribution");
    if (catCtx && charts.category_distribution) {
      destroyChart("cat");
      instances.cat = new Chart(catCtx, {
        type: "bar",
        data: {
          labels: charts.category_distribution.labels,
          datasets: [
            {
              label: "Predictions Count",
              data: charts.category_distribution.values,
              backgroundColor: [c.excellent, c.good, c.average, c.needsImprovement],
              borderRadius: 8,
            },
          ],
        },
        options: window.EPCSCharts.baseOptions({
          indexAxis: "y",
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: c.text, stepSize: 1 }, grid: { color: c.grid }, beginAtZero: true },
            y: { ticks: { color: c.text }, grid: { display: false } },
          },
        }),
      });
    }
  }

  function updateKPIs(kpis) {
    const map = {
      "kpi-total-employees": kpis.total_employees,
      "kpi-excellent": kpis.excellent_performers,
      "kpi-good": kpis.good_performers,
      "kpi-average": kpis.average_performers,
      "kpi-needs": kpis.needs_improvement,
      "kpi-predictions": kpis.total_predictions,
      "kpi-attendance": `${kpis.avg_attendance}%`,
      "kpi-productivity": `${kpis.avg_productivity}%`,
    };
    Object.entries(map).forEach(([id, val]) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    });
  }

  renderAllCharts(currentData);

  window.addEventListener("epcs:theme-changed", () => renderAllCharts(currentData));

  // AJAX filter form support
  const filterForm = document.getElementById("dashboard-filter-form");
  if (filterForm) {
    filterForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      const params = new URLSearchParams(new FormData(filterForm));
      try {
        const res = await fetch(`/api/dashboard?${params.toString()}`);
        if (!res.ok) return;
        currentData = await res.json();
        updateKPIs(currentData.kpis);
        renderAllCharts(currentData);
        window.history.replaceState({}, "", `/?${params.toString()}`);
      } catch (err) {
        if (window.EPCS) window.EPCS.showToast("Failed to refresh dashboard filters.", "danger");
      }
    });
  }
})();
