/**
 * Interactive Water Ripple & Soft Liquid Surface Effect
 * - Subtle caustic wave mesh + mouse-move water wake + click concentric splash ripples.
 * - Non-blocking (pointer-events: none fixed canvas behind UI).
 * - Automatically disabled/simplified on touch devices and prefers-reduced-motion.
 */
(function () {
  const canvas = document.getElementById("water-ripple-canvas");
  if (!canvas) return;

  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  const coarsePointerQuery = window.matchMedia("(pointer: coarse)");

  let width = 0;
  let height = 0;
  let dpr = 1;
  let ripples = [];
  let rafId = null;
  let lastMoveTime = 0;
  let lastMouseX = -999;
  let lastMouseY = -999;
  let pointerX = -999;
  let pointerY = -999;
  let wavePhase = 0;

  function isEffectActive() {
    if (reducedMotionQuery.matches) return false;
    if (coarsePointerQuery.matches) return false;
    const setting = document.documentElement.getAttribute("data-water-effect");
    return setting !== "off";
  }

  function resizeCanvas() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function getPalette() {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    return isDark
      ? {
          ringPrimary: "rgba(96, 165, 250, ",
          ringSecondary: "rgba(139, 92, 246, ",
          caustic: "rgba(56, 189, 248, 0.045)",
          glow: "rgba(59, 130, 246, 0.09)",
        }
      : {
          ringPrimary: "rgba(37, 99, 235, ",
          ringSecondary: "rgba(124, 58, 237, ",
          caustic: "rgba(37, 99, 235, 0.032)",
          glow: "rgba(59, 130, 246, 0.06)",
        };
  }

  function spawnRipple(x, y, options) {
    if (!isEffectActive()) return;
    if (ripples.length > 36) ripples.shift();

    ripples.push({
      x,
      y,
      radius: options.startRadius || 4,
      maxRadius: options.maxRadius || 110,
      speed: options.speed || 2.1,
      alpha: options.alpha || 0.32,
      lineWidth: options.lineWidth || 1.6,
      secondary: Boolean(options.secondary),
    });
  }

  function drawLiquidWaves(palette) {
    // Soft ambient liquid waves undulating slowly across the background surface
    wavePhase += 0.012;
    ctx.save();
    ctx.strokeStyle = palette.caustic;
    ctx.lineWidth = 1.25;

    const bandCount = 3;
    for (let b = 0; b < bandCount; b++) {
      const baseY = height * (0.22 + b * 0.28);
      ctx.beginPath();
      for (let x = 0; x <= width; x += 28) {
        const dx = x - pointerX;
        const dy = baseY - pointerY;
        const dist = Math.sqrt(dx * dx + dy * dy);
        const pointerInfluence = dist < 240 ? Math.sin(dist * 0.04 - wavePhase * 2) * (1 - dist / 240) * 14 : 0;
        const y =
          baseY +
          Math.sin(x * 0.0055 + wavePhase + b * 1.4) * 16 +
          Math.cos(x * 0.003 - wavePhase * 0.8) * 9 +
          pointerInfluence;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }

    // Soft fluid radial refraction glow following the cursor
    if (pointerX > 0 && pointerY > 0) {
      const grad = ctx.createRadialGradient(pointerX, pointerY, 4, pointerX, pointerY, 170);
      grad.addColorStop(0, palette.glow);
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(pointerX, pointerY, 170, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  function renderFrame() {
    ctx.clearRect(0, 0, width, height);

    if (!isEffectActive()) {
      ripples = [];
      rafId = null;
      return;
    }

    const palette = getPalette();
    drawLiquidWaves(palette);

    for (let i = ripples.length - 1; i >= 0; i--) {
      const r = ripples[i];
      r.radius += r.speed;
      const progress = r.radius / r.maxRadius;
      const opacity = r.alpha * Math.pow(1 - progress, 1.45);

      if (progress >= 1 || opacity <= 0.005) {
        ripples.splice(i, 1);
        continue;
      }

      ctx.beginPath();
      ctx.arc(r.x, r.y, r.radius, 0, Math.PI * 2);
      ctx.strokeStyle = (r.secondary ? palette.ringSecondary : palette.ringPrimary) + opacity.toFixed(3) + ")";
      ctx.lineWidth = Math.max(0.5, r.lineWidth * (1 - progress * 0.5));
      ctx.stroke();

      // Inner harmonic water ring for smooth surface realism
      if (r.radius > 16) {
        ctx.beginPath();
        ctx.arc(r.x, r.y, r.radius * 0.68, 0, Math.PI * 2);
        ctx.strokeStyle = palette.ringSecondary + (opacity * 0.45).toFixed(3) + ")";
        ctx.lineWidth = 0.85;
        ctx.stroke();
      }
    }

    rafId = window.requestAnimationFrame(renderFrame);
  }

  function ensureLoop() {
    if (!rafId && isEffectActive()) {
      rafId = window.requestAnimationFrame(renderFrame);
    }
  }

  window.addEventListener(
    "mousemove",
    function (e) {
      pointerX = e.clientX;
      pointerY = e.clientY;
      if (!isEffectActive()) return;

      const now = performance.now();
      const dist = Math.hypot(e.clientX - lastMouseX, e.clientY - lastMouseY);
      if (now - lastMoveTime > 42 && dist > 18) {
        spawnRipple(e.clientX, e.clientY, {
          startRadius: 5,
          maxRadius: 78,
          speed: 1.55,
          alpha: 0.22,
          lineWidth: 1.25,
          secondary: false,
        });
        lastMoveTime = now;
        lastMouseX = e.clientX;
        lastMouseY = e.clientY;
      }
      ensureLoop();
    },
    { passive: true }
  );

  window.addEventListener(
    "mousedown",
    function (e) {
      if (!isEffectActive()) return;
      // Primary click splash + secondary delayed harmonic ripple
      spawnRipple(e.clientX, e.clientY, {
        startRadius: 6,
        maxRadius: 155,
        speed: 2.75,
        alpha: 0.36,
        lineWidth: 2.0,
        secondary: false,
      });
      setTimeout(function () {
        spawnRipple(e.clientX, e.clientY, {
          startRadius: 4,
          maxRadius: 115,
          speed: 2.15,
          alpha: 0.26,
          lineWidth: 1.3,
          secondary: true,
        });
      }, 85);
      ensureLoop();
    },
    { passive: true }
  );

  window.addEventListener("resize", resizeCanvas);

  window.EPCSWater = {
    refresh: function () {
      if (isEffectActive()) {
        ensureLoop();
      } else {
        ctx.clearRect(0, 0, width, height);
        ripples = [];
      }
    },
  };

  resizeCanvas();
  ensureLoop();
})();
