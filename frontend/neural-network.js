/**
 * Neural Network Animation — ALFRED Chat View
 *
 * A living constellation of nodes that:
 * - Drift organically with spring physics
 * - Form transient connections (edges) based on proximity
 * - Some nodes "stray" outward then return (curiosity/exploration)
 * - Pulse and glow when ALFRED is speaking
 * - React to voice state: idle → listening → thinking → speaking
 */

export class NeuralNetwork {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: true, desynchronized: true });

    // Configuration
    this.config = {
      nodeCount: options.nodeCount || 42,
      connectionRadius: options.connectionRadius || 140,
      maxConnections: options.maxConnections || 3,
      baseSpeed: options.baseSpeed || 0.35,
      wanderStrength: options.wanderStrength || 0.15,
      returnStrength: options.returnStrength || 0.02,
      pulseSpeed: options.pulseSpeed || 1.8,
      glowIntensity: options.glowIntensity || 1,
      colors: {
        node: options.nodeColor || '#22C55E',
        nodeDim: options.nodeDimColor || '#16A34A',
        connection: options.connectionColor || '#22C55E',
        connectionActive: options.connectionActiveColor || '#4ADE80',
        glow: options.glowColor || '#22C55E',
      },
      ...options,
    };

    // State
    this.nodes = [];
    this.width = 0;
    this.height = 0;
    this.dpr = 1;
    this.running = false;
    this.rafId = null;
    this.lastTime = 0;

    // Voice/activity state
    this.state = 'idle'; // 'idle' | 'listening' | 'thinking' | 'speaking'
    this.stateProgress = 0;
    this.targetStateProgress = 0;

    // Interaction
    this.mouse = { x: -9999, y: -9999, inside: false };
    this.mouseInfluence = 80;

    // Stray nodes (indices that wander further)
    this.strayIndices = new Set();
    this.strayTimer = 0;
    this.strayInterval = 8000 + Math.random() * 12000;

    this.init();
    this.bindEvents();
  }

  init() {
    this.resize();
    this.createNodes();
    this.start();
  }

  resize() {
    const rect = this.canvas.parentElement.getBoundingClientRect();
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.width = Math.max(280, rect.width);
    this.height = Math.max(280, rect.height);
    this.canvas.width = this.width * this.dpr;
    this.canvas.height = this.height * this.dpr;
    this.canvas.style.width = this.width + 'px';
    this.canvas.style.height = this.height + 'px';
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);

    // Reposition nodes to new bounds
    this.nodes.forEach(node => {
      node.homeX = Math.max(node.radius + 20, Math.min(this.width - node.radius - 20, node.homeX));
      node.homeY = Math.max(node.radius + 20, Math.min(this.height - node.radius - 20, node.homeY));
      if (node.x < node.radius) node.x = node.radius;
      if (node.x > this.width - node.radius) node.x = this.width - node.radius;
      if (node.y < node.radius) node.y = node.radius;
      if (node.y > this.height - node.radius) node.y = this.height - node.radius;
    });
  }

  createNodes() {
    this.nodes = [];
    const centerX = this.width / 2;
    const centerY = this.height / 2;
    const maxRadius = Math.min(this.width, this.height) * 0.42;

    for (let i = 0; i < this.config.nodeCount; i++) {
      // Distribute in a loose circle with some noise
      const angle = (i / this.config.nodeCount) * Math.PI * 2 + (Math.random() - 0.5) * 0.6;
      const radius = maxRadius * (0.12 + Math.random() * 0.88);
      const homeX = centerX + Math.cos(angle) * radius;
      const homeY = centerY + Math.sin(angle) * radius;

      // Some nodes are "curious" — they stray further
      const isStray = Math.random() < 0.2;

      this.nodes.push({
        // Identity
        id: i,
        isStray,

        // Home position (anchor)
        homeX,
        homeY,

        // Current position
        x: homeX + (Math.random() - 0.5) * 30,
        y: homeY + (Math.random() - 0.5) * 30,

        // Velocity (spring physics)
        vx: (Math.random() - 0.5) * 0.5,
        vy: (Math.random() - 0.5) * 0.5,

        // Visual - LARGER, MORE VISIBLE
        radius: 3.5 + Math.random() * 4.5,
        baseRadius: 3.5 + Math.random() * 4.5,
        pulsePhase: Math.random() * Math.PI * 2,
        pulseSpeed: 0.9 + Math.random() * 0.5,

        // Connection state
        connections: [],

        // Wander target (for stray nodes)
        wanderTargetX: homeX,
        wanderTargetY: homeY,
        wanderTimer: 0,
      });
    }

    // Pick initial stray nodes
    this.updateStrayNodes();
  }

  updateStrayNodes() {
    this.strayIndices.clear();
    const strayCount = Math.max(2, Math.floor(this.config.nodeCount * 0.15));
    const indices = [...Array(this.config.nodeCount).keys()];

    // Shuffle and pick
    for (let i = indices.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [indices[i], indices[j]] = [indices[j], indices[i]];
    }

    for (let i = 0; i < strayCount; i++) {
      this.strayIndices.add(indices[i]);
      this.nodes[indices[i]].isStray = true;
    }

    // Non-stray nodes
    for (let i = strayCount; i < indices.length; i++) {
      this.nodes[indices[i]].isStray = false;
    }
  }

  bindEvents() {
    window.addEventListener('resize', () => this.resize());

    this.canvas.addEventListener('mousemove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      this.mouse.x = e.clientX - rect.left;
      this.mouse.y = e.clientY - rect.top;
      this.mouse.inside = true;
    });

    this.canvas.addEventListener('mouseleave', () => {
      this.mouse.inside = false;
      this.mouse.x = -9999;
      this.mouse.y = -9999;
    });

    // Pause when tab hidden
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) this.pause();
      else this.start();
    });
  }

  start() {
    if (this.running) return;
    this.running = true;
    this.lastTime = performance.now();
    this.tick();
  }

  pause() {
    this.running = false;
    if (this.rafId) cancelAnimationFrame(this.rafId);
  }

  setState(state) {
    const states = ['idle', 'listening', 'thinking', 'speaking'];
    if (!states.includes(state)) return;
    this.state = state;

    // Target progress for smooth transitions
    switch (state) {
      case 'idle': this.targetStateProgress = 0; break;
      case 'listening': this.targetStateProgress = 0.33; break;
      case 'thinking': this.targetStateProgress = 0.66; break;
      case 'speaking': this.targetStateProgress = 1; break;
    }
  }

  tick(time = performance.now()) {
    if (!this.running) return;

    const dt = Math.min((time - this.lastTime) / 1000, 0.05); // Cap at 50ms
    this.lastTime = time;

    // Smooth state progress
    this.stateProgress += (this.targetStateProgress - this.stateProgress) * 0.08;

    this.updateStrayLogic(dt);
    this.updatePhysics(dt);
    this.updateConnections();
    this.render();

    this.rafId = requestAnimationFrame((t) => this.tick(t));
  }

  // Debug info
  getDebugInfo() {
    const connCount = this.nodes.reduce((sum, n) => sum + n.connections.length, 0) / 2;
    return {
      nodeCount: this.nodes.length,
      connectionCount: connCount,
      width: this.width,
      height: this.height,
      state: this.state,
      running: this.running,
    };
  }

  updateStrayLogic(dt) {
    this.strayTimer += dt * 1000;

    // Periodically reassign stray nodes
    if (this.strayTimer > this.strayInterval) {
      this.strayTimer = 0;
      this.strayInterval = 8000 + Math.random() * 12000;
      this.updateStrayNodes();
    }

    this.nodes.forEach(node => {
      if (!node.isStray) return;

      node.wanderTimer += dt;

      // Pick new wander target occasionally
      if (node.wanderTimer > 3 + Math.random() * 5) {
        node.wanderTimer = 0;
        const angle = Math.random() * Math.PI * 2;
        const distance = 60 + Math.random() * 120;
        node.wanderTargetX = node.homeX + Math.cos(angle) * distance;
        node.wanderTargetY = node.homeY + Math.sin(angle) * distance;

        // Clamp to canvas
        const margin = 40;
        node.wanderTargetX = Math.max(margin, Math.min(this.width - margin, node.wanderTargetX));
        node.wanderTargetY = Math.max(margin, Math.min(this.height - margin, node.wanderTargetY));
      }
    });
  }

  updatePhysics(dt) {
    const stateMultiplier = this.getStateMultiplier();
    const baseSpeed = this.config.baseSpeed * stateMultiplier;

    this.nodes.forEach(node => {
      // Spring back to home (or wander target for stray nodes)
      const targetX = node.isStray ? node.wanderTargetX : node.homeX;
      const targetY = node.isStray ? node.wanderTargetY : node.homeY;

      const dx = targetX - node.x;
      const dy = targetY - node.y;
      const dist = Math.hypot(dx, dy);

      // Spring force
      const springForce = this.config.returnStrength * (1 + this.stateProgress * 0.5);
      node.vx += dx * springForce;
      node.vy += dy * springForce;

      // Wander force for stray nodes
      if (node.isStray) {
        const wanderDx = node.wanderTargetX - node.x;
        const wanderDy = node.wanderTargetY - node.y;
        node.vx += wanderDx * this.config.wanderStrength * 0.5;
        node.vy += wanderDy * this.config.wanderStrength * 0.5;
      }

      // Mouse influence (gentle repulsion)
      if (this.mouse.inside) {
        const mdx = node.x - this.mouse.x;
        const mdy = node.y - this.mouse.y;
        const mdist = Math.hypot(mdx, mdy);
        if (mdist < this.mouseInfluence && mdist > 1) {
          const force = (this.mouseInfluence - mdist) / this.mouseInfluence * 0.8;
          node.vx += (mdx / mdist) * force;
          node.vy += (mdy / mdist) * force;
        }
      }

      // Damping
      node.vx *= 0.92;
      node.vy *= 0.92;

      // Speed limit
      const maxSpeed = baseSpeed * (node.isStray ? 1.5 : 1) * (1 + this.stateProgress);
      const speed = Math.hypot(node.vx, node.vy);
      if (speed > maxSpeed) {
        node.vx = (node.vx / speed) * maxSpeed;
        node.vy = (node.vy / speed) * maxSpeed;
      }

      // Integrate
      node.x += node.vx * 60 * dt;
      node.y += node.vy * 60 * dt;

      // Boundary clamp (soft)
      const margin = node.radius + 10;
      if (node.x < margin) { node.x = margin; node.vx *= -0.3; }
      if (node.x > this.width - margin) { node.x = this.width - margin; node.vx *= -0.3; }
      if (node.y < margin) { node.y = margin; node.vy *= -0.3; }
      if (node.y > this.height - margin) { node.y = this.height - margin; node.vy *= -0.3; }

      // Pulse phase
      node.pulsePhase += node.pulseSpeed * dt * (1 + this.stateProgress * 2);
    });
  }

  getStateMultiplier() {
    switch (this.state) {
      case 'idle': return 1.0;
      case 'listening': return 1.3;
      case 'thinking': return 1.6;
      case 'speaking': return 2.0;
      default: return 1.0;
    }
  }

  updateConnections() {
    const radius = this.config.connectionRadius;
    const radiusSq = radius * radius;
    const maxConn = this.config.maxConnections + 1; // +1 for more visibility

    // Clear previous connections
    this.nodes.forEach(n => n.connections = []);

    // Build spatial grid for O(n) neighbor search
    const cellSize = radius;
    const cols = Math.ceil(this.width / cellSize);
    const rows = Math.ceil(this.height / cellSize);
    const grid = new Array(cols * rows).fill(null).map(() => []);

    this.nodes.forEach((node, i) => {
      const col = Math.floor(node.x / cellSize);
      const row = Math.floor(node.y / cellSize);
      if (col >= 0 && col < cols && row >= 0 && row < rows) {
        grid[col + row * cols].push({ node, index: i });
      }
    });

    // Find connections
    this.nodes.forEach((node, i) => {
      const col = Math.floor(node.x / cellSize);
      const row = Math.floor(node.y / cellSize);

      for (let dc = -1; dc <= 1; dc++) {
        for (let dr = -1; dr <= 1; dr++) {
          const gc = col + dc;
          const gr = row + dr;
          if (gc < 0 || gc >= cols || gr < 0 || gr >= rows) continue;

          const cell = grid[gc + gr * cols];
          for (const { node: other, index: j } of cell) {
            if (j <= i) continue; // Avoid duplicates and self
            if (node.connections.length >= maxConn) continue;
            if (other.connections.length >= maxConn) continue;

            const dx = other.x - node.x;
            const dy = other.y - node.y;
            const distSq = dx * dx + dy * dy;

            if (distSq < radiusSq) {
              const dist = Math.sqrt(distSq);
              const strength = 1 - dist / radius;
              node.connections.push({ target: j, strength, dist });
              other.connections.push({ target: i, strength, dist });
            }
          }
        }
      }
    });
  }

  render() {
    const { ctx, width, height, nodes, config, stateProgress } = this;

    // Clear
    ctx.clearRect(0, 0, width, height);

    // Draw connections first (behind nodes)
    this.drawConnections(ctx, nodes, config, stateProgress);

    // Draw nodes
    this.drawNodes(ctx, nodes, config, stateProgress);
  }

  drawConnections(ctx, nodes, config, stateProgress) {
    const { connection, connectionActive, glow } = config.colors;
    const speaking = stateProgress > 0.8;

    // THICKER, MORE VISIBLE CONNECTIONS
    ctx.lineWidth = speaking ? 2.5 : 1.8;
    ctx.lineCap = 'round';

    // Use a set to avoid drawing each connection twice
    const drawn = new Set();

    nodes.forEach((node, i) => {
      node.connections.forEach(conn => {
        const key = `${Math.min(i, conn.target)}-${Math.max(i, conn.target)}`;
        if (drawn.has(key)) return;
        drawn.add(key);

        const target = nodes[conn.target];
        if (!target) return;

        const dx = target.x - node.x;
        const dy = target.y - node.y;
        const dist = conn.dist;

        // Base opacity from connection strength - MUCH BRIGHTER
        let opacity = conn.strength * 0.65;

        // Boost when speaking
        if (speaking) {
          opacity *= 2.0;
        }

        // Pulse with state
        const pulse = Math.sin(performance.now() * 0.003 + i * 0.7) * 0.2 + 0.8;
        opacity *= pulse;

        if (opacity < 0.08) return;

        // Gradient along connection
        const gradient = ctx.createLinearGradient(node.x, node.y, target.x, target.y);
        const activeColor = speaking ? connectionActive : connection;

        gradient.addColorStop(0, this.hexToRgba(activeColor, opacity * 0.8));
        gradient.addColorStop(0.5, this.hexToRgba(glow, opacity));
        gradient.addColorStop(1, this.hexToRgba(activeColor, opacity * 0.8));

        ctx.strokeStyle = gradient;
        ctx.globalAlpha = 1;

        // Draw with slight curve for organic feel
        ctx.beginPath();
        ctx.moveTo(node.x, node.y);

        const midX = (node.x + target.x) / 2;
        const midY = (node.y + target.y) / 2;
        const perpX = -dy / dist * 10 * Math.sin(performance.now() * 0.001 + i);
        const perpY = dx / dist * 10 * Math.sin(performance.now() * 0.001 + i);

        ctx.quadraticCurveTo(midX + perpX, midY + perpY, target.x, target.y);
        ctx.stroke();
      });
    });
  }

  drawNodes(ctx, nodes, config, stateProgress) {
    const { node, nodeDim, glow } = config.colors;
    const speaking = stateProgress > 0.8;
    const thinking = stateProgress > 0.5 && stateProgress <= 0.8;
    const listening = stateProgress > 0.2 && stateProgress <= 0.5;

    nodes.forEach((node, i) => {
      // Pulse radius
      const pulse = Math.sin(node.pulsePhase) * 0.5 + 1;
      let radius = node.baseRadius * pulse;

      // State-based scaling - MORE DRAMATIC
      if (speaking) radius *= 1.6;
      else if (thinking) radius *= 1.35;
      else if (listening) radius *= 1.2;

      // Stray nodes slightly larger
      if (node.isStray) radius *= 1.2;

      // Opacity - BRIGHTER
      let opacity = 0.85 + pulse * 0.15;
      if (speaking) opacity = 1;

      // Color shift based on state
      let fillColor = node.isStray ? nodeDim : node;
      if (speaking) fillColor = '#4ADE80';
      else if (thinking) fillColor = '#86EFAC';

      // Glow - LARGER, BRIGHTER
      const glowRadius = radius * (speaking ? 12 : 7) * config.glowIntensity;
      const gradient = ctx.createRadialGradient(node.x, node.y, 0, node.x, node.y, glowRadius);
      gradient.addColorStop(0, this.hexToRgba(fillColor, opacity));
      gradient.addColorStop(0.4, this.hexToRgba(glow, opacity * 0.45));
      gradient.addColorStop(1, this.hexToRgba(glow, 0));

      ctx.globalAlpha = 1;
      ctx.fillStyle = gradient;
      ctx.beginPath();
      ctx.arc(node.x, node.y, glowRadius, 0, Math.PI * 2);
      ctx.fill();

      // Core - with subtle ring
      ctx.fillStyle = this.hexToRgba(fillColor, opacity);
      ctx.beginPath();
      ctx.arc(node.x, node.y, radius, 0, Math.PI * 2);
      ctx.fill();

      // Ring for stray nodes
      if (node.isStray) {
        ctx.strokeStyle = this.hexToRgba('#4ADE80', 0.6);
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(node.x, node.y, radius + 3, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Inner highlight
      if (speaking || thinking) {
        ctx.fillStyle = this.hexToRgba('#FFFFFF', speaking ? 0.35 : 0.2);
        ctx.beginPath();
        ctx.arc(node.x - radius * 0.3, node.y - radius * 0.3, radius * 0.45, 0, Math.PI * 2);
        ctx.fill();
      }
    });
  }

  hexToRgba(hex, alpha) {
    const clean = hex.replace('#', '');
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  destroy() {
    this.pause();
    window.removeEventListener('resize', this.resize);
    this.canvas.removeEventListener('mousemove', this.mouseMoveHandler);
    this.canvas.removeEventListener('mouseleave', this.mouseLeaveHandler);
  }
}

/**
 * Factory function for easy instantiation
 */
export function createNeuralNetwork(canvas, options) {
  return new NeuralNetwork(canvas, options);
}