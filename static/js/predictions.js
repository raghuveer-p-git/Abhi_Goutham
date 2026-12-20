/**
 * Interactive ML Prediction Page Controller
 */
(function () {
  const form = document.getElementById("ml-prediction-form");
  if (!form) return;

  const empSelect = document.getElementById("employee-prefill-select");
  const attInput = document.getElementById("pred-attendance");
  const prodInput = document.getElementById("pred-productivity");
  const expInput = document.getElementById("pred-experience");
  const evalInput = document.getElementById("pred-evaluation");

  const loaderEl = document.getElementById("prediction-loader");
  const emptyEl = document.getElementById("prediction-empty-state");
  const resultEl = document.getElementById("prediction-result-card");

  // Sync range sliders <-> number inputs
  document.querySelectorAll("[data-sync-target]").forEach((slider) => {
    const target = document.getElementById(slider.getAttribute("data-sync-target"));
    if (!target) return;
    slider.addEventListener("input", () => { target.value = slider.value; });
    target.addEventListener("input", () => { slider.value = target.value; });
  });

  if (empSelect) {
    empSelect.addEventListener("change", function () {
      const opt = this.options[this.selectedIndex];
      if (!opt || !opt.value) return;
      attInput.value = opt.getAttribute("data-att") || "";
      prodInput.value = opt.getAttribute("data-prod") || "";
      expInput.value = opt.getAttribute("data-exp") || "";
      evalInput.value = opt.getAttribute("data-eval") || "";

      ["pred-attendance", "pred-productivity", "pred-experience", "pred-evaluation"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.dispatchEvent(new Event("input"));
      });
    });
  }

  function categoryStyle(category) {
    switch (category) {
      case "Excellent":
        return { badgeClass: "badge-excellent", barColor: "#10b981", icon: "bi-award-fill" };
      case "Good":
        return { badgeClass: "badge-good", barColor: "#2563eb", icon: "bi-hand-thumbs-up-fill" };
      case "Average":
        return { badgeClass: "badge-average", barColor: "#f59e0b", icon: "bi-dash-circle-fill" };
      default:
        return { badgeClass: "badge-needs-improvement", barColor: "#ef4444", icon: "bi-exclamation-triangle-fill" };
    }
  }

  form.addEventListener("submit", async function (e) {
    e.preventDefault();

    const att = parseFloat(attInput.value);
    const prod = parseFloat(prodInput.value);
    const exp = parseFloat(expInput.value);
    const evalScore = parseFloat(evalInput.value);

    if (
      Number.isNaN(att) || att < 0 || att > 100 ||
      Number.isNaN(prod) || prod < 0 || prod > 100 ||
      Number.isNaN(exp) || exp < 0 || exp > 60 ||
      Number.isNaN(evalScore) || evalScore < 0 || evalScore > 100
    ) {
      window.EPCS.showToast("Please verify all inputs are within valid ranges.", "danger");
      return;
    }

    if (emptyEl) emptyEl.style.display = "none";
    resultEl.style.display = "none";
    loaderEl.classList.add("active");

    try {
      const res = await fetch("/api/predict", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": window.EPCS.csrfToken,
        },
        body: JSON.stringify({
          employee_id: empSelect ? empSelect.value : null,
          attendance_pct: att,
          productivity_pct: prod,
          experience_years: exp,
          evaluation_score: evalScore,
        }),
      });

      const data = await res.json();
      loaderEl.classList.remove("active");

      if (!res.ok) {
        if (emptyEl) emptyEl.style.display = "block";
        window.EPCS.showToast(data.error || "Prediction failed.", "danger");
        return;
      }

      const style = categoryStyle(data.predicted_category);
      const badgeEl = document.getElementById("result-category-badge");
      badgeEl.className = `badge-category fs-5 px-4 py-2 ${style.badgeClass}`;
      badgeEl.innerHTML = `<i class="bi ${style.icon}"></i> ${data.predicted_category}`;

      document.getElementById("result-max-prob").textContent = `${(data.max_probability * 100).toFixed(1)}%`;
      document.getElementById("result-model-name").textContent = `${data.model_name} (v${data.model_version})`;
      document.getElementById("result-timestamp").textContent = data.predicted_at;
      document.getElementById("result-disclaimer").textContent = data.probability_disclaimer;

      document.getElementById("summary-att").textContent = `${data.inputs.attendance_pct}%`;
      document.getElementById("summary-prod").textContent = `${data.inputs.productivity_pct}%`;
      document.getElementById("summary-exp").textContent = `${data.inputs.experience_years} yrs`;
      document.getElementById("summary-eval").textContent = `${data.inputs.evaluation_score}/100`;

      const probsContainer = document.getElementById("result-probabilities-list");
      const order = ["Excellent", "Good", "Average", "Needs Improvement"];
      probsContainer.innerHTML = order
        .map((cat) => {
          const probPct = ((data.probabilities[cat] || 0) * 100).toFixed(1);
          const catMeta = categoryStyle(cat);
          return `
            <div class="mb-3">
              <div class="d-flex justify-content-between small fw-semibold mb-1">
                <span>${cat}</span>
                <span>${probPct}%</span>
              </div>
              <div class="metric-progress">
                <div class="metric-progress-bar" style="width: ${probPct}%; background: ${catMeta.barColor};"></div>
              </div>
            </div>
          `;
        })
        .join("");

      resultEl.style.display = "block";
      resultEl.classList.remove("result-pop");
      void resultEl.offsetWidth;
      resultEl.classList.add("result-pop");
      window.EPCS.showToast(`Prediction saved to history (#${data.prediction_id}).`, "success");
    } catch (err) {
      loaderEl.classList.remove("active");
      if (emptyEl) emptyEl.style.display = "block";
      window.EPCS.showToast("Network error while contacting prediction service.", "danger");
    }
  });
})();
