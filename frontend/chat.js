/**
 * Chat View — ALFRED Main Conversation Interface
 *
 * Features:
 * - Neural network background animation
 * - Streaming message support
 * - Model selector with capability badges
 * - Thought process drawer
 * - Voice gate integration
 * - Approval bar for pending actions
 */

import { createNeuralNetwork } from './neural-network.js';

export class ChatView {
  constructor(container, api, events) {
    this.container = container;
    this.api = api;
    this.events = events;
    this.neuralNet = null;

    // State
    this.messages = [];
    this.isStreaming = false;
    this.currentStreamMessage = null;
    this.awaitingName = false;
    this.userName = localStorage.getItem('alfred.userName') || '';
    this.voiceUnlocked = false;
    this.speechOn = localStorage.getItem('alfred.speech') !== 'off';
    this.currentVoice = localStorage.getItem('alfred.voice') || 'alfred';
    this.ttsAvailable = false;
    this.thoughtOpen = false;

    // Model selection
    this.selectedModel = 'mock';
    this.availableModels = [];

    // DOM refs
    this.refs = {};

    this.init();
  }

  async init() {
    this.render();
    this.cacheRefs();
    this.bindEvents();
    this.initNeuralNetwork();
    await this.loadVoices();
    await this.loadModels();
    this.showInitialMessage();
  }

  render() {
    this.container.innerHTML = `
      <section id="chat-view" class="chat-view" data-view="chat">
        <!-- Neural Network Background -->
        <div class="neural-canvas-container" aria-hidden="true">
          <canvas class="neural-canvas" id="neuralCanvas"></canvas>
        </div>

        <!-- Conversation Area -->
        <div class="chat-conversation" id="conversation" role="log" aria-live="polite" aria-label="Conversation">
          <div class="chat-messages" id="messages"></div>

          <!-- Typing indicator -->
          <div class="chat-typing hidden" id="typingIndicator" aria-hidden="true">
            <div class="typing-dots">
              <span></span><span></span><span></span>
            </div>
            <span class="typing-text">Alfred is thinking...</span>
          </div>
        </div>

        <!-- Thought Process Drawer -->
        <details class="thought-drawer" id="thoughtDrawer" aria-expanded="false">
          <summary class="thought-header">
            <span>Alfred's thought process</span>
            <svg class="thought-chevron" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M6 9l6 6 6-6"/>
            </svg>
          </summary>
          <div class="thought-content" id="thoughtContent"></div>
        </details>

        <!-- Approval Bar -->
        <div class="approval-bar" id="approvalBar" role="alert" aria-live="assertive"></div>

        <!-- Composer -->
        <form class="chat-composer" id="composerForm" aria-label="Send message">
          <div class="composer-left">
            <div class="model-selector" id="modelSelector">
              <button type="button" class="model-selector-trigger" id="modelTrigger" aria-haspopup="listbox" aria-expanded="false">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                  <rect x="2" y="3" width="20" height="14" rx="2"/>
                  <path d="M8 21h8M12 17v4"/>
                </svg>
                <span id="modelLabel">Mock Model</span>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                  <path d="M6 9l6 6 6-6"/>
                </svg>
              </button>
              <div class="model-selector-dropdown hidden" id="modelDropdown" role="listbox" aria-label="Select model"></div>
            </div>

            <div class="capability-pills" id="capabilityPills" aria-label="Active capabilities"></div>
          </div>

          <textarea
            class="chat-composer-input"
            id="composerInput"
            placeholder="Speak or type to Alfred..."
            rows="1"
            aria-label="Message input"
            autocomplete="off"
          ></textarea>

          <div class="chat-composer-actions">
            <button type="button" class="btn btn-secondary btn-sm" id="micButton" aria-label="Voice input">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                <line x1="12" y1="19" x2="12" y2="22"/>
              </svg>
            </button>
            <button type="submit" class="btn btn-primary btn-sm" id="sendButton" aria-label="Send message">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <line x1="22" y1="2" x2="11" y2="13"/>
                <polygon points="22 2 15 22 11 13 2 9 22 2"/>
              </svg>
            </button>
          </div>
        </form>

        <!-- Voice Gate (overlay) -->
        <div class="voice-gate hidden" id="voiceGate" role="dialog" aria-modal="true" aria-labelledby="voiceGateTitle">
          <div class="voice-gate-card">
            <div class="voice-gate-icon" aria-hidden="true">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                <line x1="12" y1="19" x2="12" y2="22"/>
              </svg>
            </div>
            <h2 id="voiceGateTitle" class="voice-gate-title">Wake Alfred's voice</h2>
            <p class="voice-gate-text">Tap once to allow Alfred to greet you and speak every response aloud. This is required by your browser's audio policy.</p>
            <button class="btn btn-primary btn-lg" id="enableVoiceBtn">Enable Alfred's voice</button>
          </div>
        </div>
      </section>
    `;
  }

  cacheRefs() {
    this.refs = {
      view: this.container.querySelector('#chat-view'),
      canvas: this.container.querySelector('#neuralCanvas'),
      messages: this.container.querySelector('#messages'),
      typingIndicator: this.container.querySelector('#typingIndicator'),
      typingText: this.container.querySelector('.typing-text'),
      thoughtDrawer: this.container.querySelector('#thoughtDrawer'),
      thoughtContent: this.container.querySelector('#thoughtContent'),
      approvalBar: this.container.querySelector('#approvalBar'),
      composerForm: this.container.querySelector('#composerForm'),
      composerInput: this.container.querySelector('#composerInput'),
      sendButton: this.container.querySelector('#sendButton'),
      micButton: this.container.querySelector('#micButton'),
      modelTrigger: this.container.querySelector('#modelTrigger'),
      modelLabel: this.container.querySelector('#modelLabel'),
      modelDropdown: this.container.querySelector('#modelDropdown'),
      capabilityPills: this.container.querySelector('#capabilityPills'),
      voiceGate: this.container.querySelector('#voiceGate'),
      enableVoiceBtn: this.container.querySelector('#enableVoiceBtn'),
    };
  }

  bindEvents() {
    // Composer submit
    this.refs.composerForm.addEventListener('submit', (e) => {
      e.preventDefault();
      this.sendMessage();
    });

    // Auto-resize textarea
    this.refs.composerInput.addEventListener('input', () => this.autoResizeTextarea());

    // Enter to send, Shift+Enter for newline
    this.refs.composerInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        this.sendMessage();
      }
    });

    // Mic button
    this.refs.micButton.addEventListener('click', () => this.toggleMic());

    // Model selector
    this.refs.modelTrigger.addEventListener('click', () => this.toggleModelDropdown());
    document.addEventListener('click', (e) => {
      if (!this.refs.modelTrigger.contains(e.target) && !this.refs.modelDropdown.contains(e.target)) {
        this.closeModelDropdown();
      }
    });

    // Voice gate
    this.refs.enableVoiceBtn.addEventListener('click', () => this.enableVoice());

    // Thought drawer
    this.refs.thoughtDrawer.addEventListener('toggle', () => {
      this.thoughtOpen = this.refs.thoughtDrawer.open;
    });

    // Keyboard shortcuts
    document.addEventListener('keydown', (e) => {
      if (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT') return;
      if (e.key === '/') { e.preventDefault(); this.refs.composerInput.focus(); }
      if (e.key === 'Escape') { this.closeModelDropdown(); this.refs.composerInput.blur(); }
    });

    // Voice state changes from events
    this.events.on('voice:state', (state) => this.onVoiceState(state));
    this.events.on('voice:speaking', (speaking) => this.onSpeaking(speaking));
    this.events.on('command:start', () => this.onCommandStart());
    this.events.on('command:complete', (plan) => this.onCommandComplete(plan));
    this.events.on('command:error', (err) => this.onCommandError(err));
    this.events.on('approval:required', (plan) => this.showApprovalBar(plan));
    this.events.on('approval:resolved', () => this.hideApprovalBar());
  }

  initNeuralNetwork() {
    if (!this.refs.canvas) return;

    // Check for reduced motion preference
    const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReduced) {
      this.refs.canvas.style.display = 'none';
      return;
    }

    const containerWidth = this.refs.canvas.parentElement.clientWidth || 400;
    this.neuralNet = createNeuralNetwork(this.refs.canvas, {
      nodeCount: Math.min(52, Math.max(32, Math.floor(containerWidth / 10))),
      connectionRadius: 150,
      maxConnections: 4,
      baseSpeed: 0.35,
      wanderStrength: 0.15,
      returnStrength: 0.02,
      glowIntensity: 1.2,
    });

    // Set initial state
    this.neuralNet.setState('idle');

    // Debug: log neural network info after a moment
    setTimeout(() => {
      if (this.neuralNet && this.neuralNet.getDebugInfo) {
        console.log('[NeuralNetwork]', this.neuralNet.getDebugInfo());
      }
    }, 1000);
  }

  onVoiceState(state) {
    if (this.neuralNet) {
      this.neuralNet.setState(state);
    }

    // Update mic button appearance
    this.refs.micButton.classList.remove('listening');
    if (state === 'listening') {
      this.refs.micButton.classList.add('listening');
    }
  }

  onSpeaking(speaking) {
    if (this.neuralNet) {
      this.neuralNet.setState(speaking ? 'speaking' : 'idle');
    }
  }

  onCommandStart() {
    this.isStreaming = true;
    this.showTypingIndicator();
    if (this.neuralNet) this.neuralNet.setState('thinking');
  }

  onCommandComplete(plan) {
    this.isStreaming = false;
    this.hideTypingIndicator();

    if (this.neuralNet) this.neuralNet.setState('speaking');

    // Add Alfred's reply
    this.addMessage({
      role: 'alfred',
      content: plan.reply || 'Done.',
      steps: plan.actions || [],
      results: plan.results || [],
      source: plan.source,
      risk: plan.risk,
    });

    // Update thought drawer
    this.updateThoughtDrawer(plan);

    // Speak if enabled
    if (this.speechOn && plan.reply) {
      this.events.emit('tts:speak', plan.reply);
    }

    // Check for approval needed
    if (plan.requires_approval) {
      this.showApprovalBar(plan);
    }

    // Scroll to bottom
    this.scrollToBottom();
  }

  onCommandError(error) {
    this.isStreaming = false;
    this.hideTypingIndicator();
    if (this.neuralNet) this.neuralNet.setState('idle');

    this.addMessage({
      role: 'alfred',
      content: `I could not complete that: ${error.message || error}`,
      error: true,
    });
    this.scrollToBottom();
  }

  async sendMessage() {
    const text = this.refs.composerInput.value.trim();
    if (!text || this.isStreaming) return;

    this.refs.composerInput.value = '';
    this.autoResizeTextarea();

    // Add user message
    this.addMessage({ role: 'user', content: text });

    // Handle name capture
    if (this.awaitingName) {
      this.userName = text;
      localStorage.setItem('alfred.userName', this.userName);
      this.awaitingName = false;
      const greeting = this.getGreeting() + ', ' + this.userName + '. How may I assist?';
      this.addMessage({ role: 'alfred', content: greeting });
      if (this.speechOn) this.events.emit('tts:speak', greeting);
      return;
    }

    // Send to API
    try {
      this.events.emit('command:start');
      const response = await this.api.post('/api/commands', {
        transcript: text,
        actor: this.userName || 'demo-user',
        model: this.selectedModel,
      });
      this.events.emit('command:complete', response.plan);
    } catch (err) {
      this.events.emit('command:error', err);
    }
  }

  addMessage(message) {
    const el = document.createElement('div');
    el.className = `chat-message ${message.role}`;
    el.dataset.timestamp = Date.now();

    const avatar = message.role === 'alfred'
      ? `<div class="chat-avatar alfred" aria-hidden="true">A</div>`
      : `<div class="chat-avatar user" aria-hidden="true">${this.userName ? this.userName[0].toUpperCase() : 'U'}</div>`;

    const bubbleClass = message.error ? 'chat-bubble error' : 'chat-bubble';
    const content = this.escapeHtml(message.content);

    el.innerHTML = `
      ${message.role === 'user' ? '' : avatar}
      <div class="${bubbleClass}">${content}</div>
      ${message.role === 'user' ? avatar : ''}
    `;

    this.refs.messages.appendChild(el);
    this.messages.push(message);

    // Limit message history in DOM (keep last 100)
    while (this.refs.messages.children.length > 100) {
      this.refs.messages.removeChild(this.refs.messages.firstChild);
    }

    return el;
  }

  updateThoughtDrawer(plan) {
    if (!plan) {
      this.refs.thoughtContent.innerHTML = '<p style="color: var(--dim);">No thought process available.</p>';
      return;
    }

    let html = '';

    if (plan.source) {
      html += `<div class="thought-step"><span class="thought-step-label">Source:</span><span class="thought-step-detail">${this.escapeHtml(plan.source)}</span></div>`;
    }

    html += `<div class="thought-step"><span class="thought-step-label">Risk:</span><span class="thought-step-detail" style="color: ${this.getRiskColor(plan.risk)}; text-transform: capitalize;">${plan.risk || 'low'}</span></div>`;

    if (plan.actions && plan.actions.length) {
      html += '<div class="thought-step"><span class="thought-step-label">Plan:</span></div>';
      plan.actions.forEach((action, i) => {
        const kindBadge = action.kind === 'external' ? '<span class="badge badge-warning" style="font-size: 9px; margin-left: 6px;">dry run</span>' : '';
        html += `<div class="thought-step" style="padding-left: 18px;"><span class="thought-step-label">${i + 1}.</span><span class="thought-step-detail">${this.escapeHtml(action.tool)}.${this.escapeHtml(action.operation)}${kindBadge}</span></div>`;
      });
    } else {
      html += '<div class="thought-step"><span class="thought-step-label">Plan:</span><span class="thought-step-detail" style="color: var(--dim);">No actions planned.</span></div>';
    }

    if (plan.results && plan.results.length) {
      html += '<div class="thought-step"><span class="thought-step-label">Results:</span></div>';
      plan.results.forEach(result => {
        const color = result.ok ? 'var(--green)' : 'var(--red)';
        html += `<div class="thought-step" style="padding-left: 18px;"><span class="thought-step-label" style="color: ${color};">${result.ok ? '✓' : '✗'}</span><span class="thought-step-detail">${this.escapeHtml(result.output)}</span></div>`;
      });
    }

    this.refs.thoughtContent.innerHTML = html;
  }

  showTypingIndicator(text = 'Alfred is thinking...') {
    this.refs.typingText.textContent = text;
    this.refs.typingIndicator.classList.remove('hidden');
    this.scrollToBottom();
  }

  hideTypingIndicator() {
    this.refs.typingIndicator.classList.add('hidden');
  }

  showApprovalBar(plan) {
    const actionsHtml = (plan.actions || []).map(a =>
      `<div style="display:flex;align-items:center;gap:8px;padding:4px 0;">
        <span style="color:var(--green);font-family:var(--font-mono);font-size:11px;">${this.escapeHtml(a.tool)}.${this.escapeHtml(a.operation)}</span>
        ${a.kind === 'external' ? '<span class="badge badge-warning" style="font-size:9px;">dry run</span>' : ''}
        ${a.environment ? `<span class="badge badge-neutral" style="font-size:9px;">${this.escapeHtml(a.environment)}</span>` : ''}
      </div>`
    ).join('');

    const riskClass = plan.risk || 'low';
    this.refs.approvalBar.innerHTML = `
      <div class="approval-header">
        <div class="approval-risk ${riskClass}">
          <span class="status-dot" style="width:6px;height:6px;"></span>
          ${riskClass.toUpperCase()} risk — approval required
        </div>
      </div>
      <div style="font-size:12px;color:var(--muted);margin-bottom:8px;">${actionsHtml}</div>
      <div class="approval-actions">
        <button class="btn btn-primary" onclick="window.alfredChat.approvePlan('${plan.id}', true)">Approve</button>
        <button class="btn btn-secondary" onclick="window.alfredChat.approvePlan('${plan.id}', false)">Cancel</button>
      </div>
    `;
    this.refs.approvalBar.classList.add('visible');
    this.scrollToBottom();

    // Expose approve method globally for inline handler
    window.alfredChat = this;
  }

  hideApprovalBar() {
    this.refs.approvalBar.classList.remove('visible');
    this.refs.approvalBar.innerHTML = '';
  }

  async approvePlan(planId, approved) {
    try {
      const response = await this.api.post(`/api/plans/${planId}/approve`, {
        method: 'checkbox',
        confirmation: approved,
        actor: this.userName || 'demo-user',
      });

      const message = approved
        ? `Approved. ${(response.plan.results || []).map(r => r.output).join(' ')}`
        : 'Cancelled. Nothing was executed.';

      this.addMessage({ role: 'alfred', content: message });
      if (this.speechOn) this.events.emit('tts:speak', message);
      this.hideApprovalBar();
      this.scrollToBottom();
    } catch (err) {
      this.addMessage({ role: 'alfred', content: `Could not record that: ${err.message}`, error: true });
    }
  }

  toggleMic() {
    if (!('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)) {
      this.addMessage({ role: 'alfred', content: 'Speech recognition is unavailable here. You can type your instruction instead.' });
      return;
    }

    this.events.emit('mic:toggle');
  }

  toggleModelDropdown() {
    const isOpen = !this.refs.modelDropdown.classList.contains('hidden');
    if (isOpen) this.closeModelDropdown();
    else this.openModelDropdown();
  }

  openModelDropdown() {
    this.renderModelDropdown();
    this.refs.modelDropdown.classList.remove('hidden');
    this.refs.modelTrigger.setAttribute('aria-expanded', 'true');
  }

  closeModelDropdown() {
    this.refs.modelDropdown.classList.add('hidden');
    this.refs.modelTrigger.setAttribute('aria-expanded', 'false');
  }

  renderModelDropdown() {
    const models = this.availableModels.length ? this.availableModels : [
      { id: 'mock', label: 'Mock Model', capability: 'offline', description: 'Deterministic, no network' },
      { id: 'fcc', label: 'FCC (Local NIM)', capability: 'local', description: 'Free Claude Code via NVIDIA NIM' },
      { id: 'huggingface', label: 'Hugging Face Router', capability: 'cloud', description: 'Cloud LLM via HF Router' },
    ];

    this.refs.modelDropdown.innerHTML = models.map(model => `
      <div class="model-option ${model.id === this.selectedModel ? 'selected' : ''}"
           role="option"
           aria-selected="${model.id === this.selectedModel}"
           data-model="${model.id}"
           tabindex="0">
        <div class="model-option-info">
          <span class="model-option-name">${this.escapeHtml(model.label)}</span>
          <span class="model-option-capability">${this.escapeHtml(model.capability)}</span>
        </div>
        ${model.id === this.selectedModel ? `
          <svg class="model-option-check" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3">
            <polyline points="20 6 9 17 4 12"/>
          </svg>
        ` : ''}
      </div>
    `).join('');

    // Bind clicks
    this.refs.modelDropdown.querySelectorAll('.model-option').forEach(opt => {
      opt.addEventListener('click', () => this.selectModel(opt.dataset.model));
      opt.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          this.selectModel(opt.dataset.model);
        }
      });
    });
  }

  async selectModel(modelId) {
    this.selectedModel = modelId;
    const model = this.availableModels.find(m => m.id === modelId) || { label: modelId };
    this.refs.modelLabel.textContent = model.label;
    this.closeModelDropdown();

    // Update capability pills
    this.updateCapabilityPills(modelId);

    // Persist
    localStorage.setItem('alfred.selectedModel', modelId);

    // Notify
    this.events.emit('model:change', modelId);
  }

  updateCapabilityPills(modelId) {
    const capabilities = {
      mock: ['offline', 'deterministic'],
      fcc: ['local', 'nim', 'private'],
      huggingface: ['cloud', 'router'],
    };

    const caps = capabilities[modelId] || [];
    this.refs.capabilityPills.innerHTML = caps.map(c =>
      `<span class="capability-pill active">${this.escapeHtml(c)}</span>`
    ).join('');
  }

  async loadModels() {
    try {
      const response = await this.api.get('/api/models');
      this.availableModels = response.models || [];

      // Add mock as default
      if (!this.availableModels.find(m => m.id === 'mock')) {
        this.availableModels.unshift({
          id: 'mock',
          label: 'Mock Model',
          capability: 'offline',
          description: 'Deterministic, no network',
        });
      }

      // Restore saved selection
      const saved = localStorage.getItem('alfred.selectedModel');
      if (saved && this.availableModels.find(m => m.id === saved)) {
        this.selectedModel = saved;
      }

      this.refs.modelLabel.textContent = this.availableModels.find(m => m.id === this.selectedModel)?.label || 'Mock Model';
      this.updateCapabilityPills(this.selectedModel);
    } catch (err) {
      console.warn('Could not load models:', err);
      // Fallback handled in renderModelDropdown
    }
  }

  async loadVoices() {
    try {
      const response = await this.api.get('/api/tts/voices');
      if (response.voices) {
        this.ttsAvailable = true;
        this.populateVoiceSelector(response.voices);
      }
    } catch (err) {
      console.warn('Kokoro voices not available, using browser TTS');
      this.populateBrowserVoices();
    }
  }

  populateVoiceSelector(voices) {
    // This would be used if we add a voice selector to the chat UI
    // For now, voices are selected via the voice gate or settings
  }

  populateBrowserVoices() {
    if (!('speechSynthesis' in window)) return;
    const voices = speechSynthesis.getVoices().filter(v => /^en/i.test(v.lang));
    // Could populate a selector here
  }

  enableVoice() {
    this.voiceUnlocked = true;
    this.refs.voiceGate.classList.add('hidden');

    // Play a test utterance
    if (this.speechOn) {
      this.events.emit('tts:speak', "Alfred is ready.");
    }
  }

  showInitialMessage() {
    if (!this.userName) {
      this.awaitingName = true;
      const greeting = this.getGreeting() + ', Boss. How shall I refer to you?';
      this.addMessage({ role: 'alfred', content: greeting });
      if (this.speechOn) this.events.emit('tts:speak', greeting);
    } else {
      const greeting = this.getGreeting() + ', ' + this.userName + '. How may I assist?';
      this.addMessage({ role: 'alfred', content: greeting });
      if (this.speechOn) {
        setTimeout(() => this.events.emit('tts:speak', greeting), 250);
      }
    }
  }

  getGreeting() {
    const h = new Date().getHours();
    return h < 4 ? 'Hello' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  }

  autoResizeTextarea() {
    const ta = this.refs.composerInput;
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 160) + 'px';
  }

  scrollToBottom() {
    requestAnimationFrame(() => {
      this.refs.messages.scrollTop = this.refs.messages.scrollHeight;
    });
  }

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  getRiskColor(risk) {
    switch (risk) {
      case 'high': return 'var(--red)';
      case 'medium': return 'var(--amber)';
      default: return 'var(--green)';
    }
  }

  // Public API for external control
  focus() { this.refs.composerInput.focus(); }
  clear() { this.refs.messages.innerHTML = ''; this.messages = []; }
  destroy() {
    if (this.neuralNet) this.neuralNet.destroy();
    this.events.off('voice:state');
    this.events.off('voice:speaking');
    this.events.off('command:start');
    this.events.off('command:complete');
    this.events.off('command:error');
    this.events.off('approval:required');
    this.events.off('approval:resolved');
  }
}

/**
 * Factory function
 */
export function createChatView(container, api, events) {
  return new ChatView(container, api, events);
}