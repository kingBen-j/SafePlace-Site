/* ══════════════════════════════════════════════
   PARTICLE ENGINE — reusable (extrait de Accueil.html)
══════════════════════════════════════════════ */
function createParticleSystem(canvas, opts) {
  opts = Object.assign({
    count: 60,
    colors: ['rgba(159,247,0,', 'rgba(255,255,255,', 'rgba(100,200,120,'],
    shapes: ['cross', 'dot', 'circle', 'star'],
    mouseRepel: true,
    maxRepelDist: 110,
    speedMultiplier: 1,
    sizeRange: [2, 8],
  }, opts);

  const ctx = canvas.getContext('2d');
  let W, H, dpr;
  let mouseX = -9999, mouseY = -9999;
  const particles = [];

  function resize() {
    dpr = window.devicePixelRatio || 1;
    const parent = canvas.parentElement;
    W = parent.offsetWidth;
    H = parent.offsetHeight;
    canvas.width  = W * dpr;
    canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  class Particle {
    constructor(boot) {
      this.reset(boot);
    }
    reset(randomY) {
      this.x = Math.random() * W;
      this.y = randomY ? Math.random() * H : H + 10;
      this.vx = (Math.random() - 0.5) * 0.4 * opts.speedMultiplier;
      this.vy = -(Math.random() * 0.55 + 0.15) * opts.speedMultiplier;
      this.size = opts.sizeRange[0] + Math.random() * (opts.sizeRange[1] - opts.sizeRange[0]);
      this.life = 0;
      this.maxLife = Math.random() * 280 + 120;
      this.color = opts.colors[Math.floor(Math.random() * opts.colors.length)];
      this.shape = opts.shapes[Math.floor(Math.random() * opts.shapes.length)];
      this.rot = Math.random() * Math.PI * 2;
      this.rotSpeed = (Math.random() - 0.5) * 0.025;
      this.wobble = Math.random() * Math.PI * 2;
      this.wobbleSpeed = 0.01 + Math.random() * 0.03;
    }
    update() {
      this.life++;
      this.wobble += this.wobbleSpeed;
      this.rot += this.rotSpeed;

      if (opts.mouseRepel) {
        const dx = this.x - mouseX, dy = this.y - mouseY;
        const d = Math.sqrt(dx*dx + dy*dy);
        if (d < opts.maxRepelDist && d > 0) {
          const f = ((opts.maxRepelDist - d) / opts.maxRepelDist) ** 2 * 3;
          const a = Math.atan2(dy, dx);
          this.vx += Math.cos(a) * f;
          this.vy += Math.sin(a) * f;
        }
      }

      this.vx += Math.sin(this.wobble) * 0.012;
      this.vx *= 0.97;
      this.vy *= 0.984;
      this.vy -= 0.008 + Math.random() * 0.008;
      this.x += this.vx;
      this.y += this.vy;

      if (this.y < -15 || this.x < -20 || this.x > W + 20 || this.life > this.maxLife) {
        this.reset(false);
      }
    }
    draw() {
      const p = this.life / this.maxLife;
      const alpha = p < 0.12 ? p / 0.12 : p > 0.72 ? 1 - (p - 0.72) / 0.28 : 1;
      const c = this.color + (alpha * 0.8) + ')';
      ctx.save();
      ctx.translate(this.x, this.y);
      ctx.rotate(this.rot);
      ctx.globalAlpha = alpha;

      if (this.shape === 'cross') {
        ctx.strokeStyle = c;
        ctx.lineWidth = Math.max(0.8, this.size * 0.3);
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(-this.size, 0); ctx.lineTo(this.size, 0);
        ctx.moveTo(0, -this.size * 1.35); ctx.lineTo(0, this.size * 1.35);
        ctx.stroke();
      } else if (this.shape === 'star') {
        ctx.fillStyle = c;
        ctx.beginPath();
        for (let i = 0; i < 8; i++) {
          const a = (i / 8) * Math.PI * 2;
          const r = i % 2 === 0 ? this.size : this.size * 0.42;
          i === 0 ? ctx.moveTo(Math.cos(a)*r, Math.sin(a)*r) : ctx.lineTo(Math.cos(a)*r, Math.sin(a)*r);
        }
        ctx.closePath();
        ctx.fill();
      } else if (this.shape === 'circle') {
        ctx.strokeStyle = c;
        ctx.lineWidth = Math.max(0.6, this.size * 0.22);
        ctx.beginPath();
        ctx.arc(0, 0, this.size * 0.65, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        ctx.fillStyle = c;
        ctx.beginPath();
        ctx.arc(0, 0, this.size * 0.45, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  resize();
  for (let i = 0; i < opts.count; i++) particles.push(new Particle(true));

  // Mouse tracking on parent
  const parent = canvas.parentElement;
  if (opts.mouseRepel) {
    parent.addEventListener('mousemove', e => {
      const r = parent.getBoundingClientRect();
      mouseX = e.clientX - r.left;
      mouseY = e.clientY - r.top;
    });
    parent.addEventListener('mouseleave', () => { mouseX = -9999; mouseY = -9999; });
    parent.addEventListener('touchmove', e => {
      const r = parent.getBoundingClientRect();
      mouseX = e.touches[0].clientX - r.left;
      mouseY = e.touches[0].clientY - r.top;
    }, { passive: true });
    parent.addEventListener('touchend', () => { mouseX = -9999; mouseY = -9999; });
  }

  window.addEventListener('resize', resize);

  let running = true;
  (function loop() {
    if (!running) return;
    ctx.clearRect(0, 0, W, H);

    // Mouse glow
    if (opts.mouseRepel && mouseX > 0) {
      const g = ctx.createRadialGradient(mouseX, mouseY, 0, mouseX, mouseY, opts.maxRepelDist);
      g.addColorStop(0, 'rgba(159,247,0,0.04)');
      g.addColorStop(1, 'transparent');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, W, H);
    }

    for (const p of particles) { p.update(); p.draw(); }
    requestAnimationFrame(loop);
  })();

  return { stop: () => { running = false; } };
}
