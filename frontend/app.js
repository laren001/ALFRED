/**
 * ALFRED — Main Application Entry Point
 *
 * Initializes all views, handles routing, and manages global state.
 */

import { createChatView } from './chat.js';
import { api } from './api.js';
import { bus as events } from './events.js';

// Styles loaded via <link rel="stylesheet"> in index.html

// View instances
let chatView = null;
let currentView = 'chat';
const views = {};

// Global state
const state = {
  userName: localStorage.getItem('alfred.userName') || '',
  voiceUnlocked: false,
  speechOn: localStorage.getItem('alfred.speech') !== 'off',
  currentVoice: localStorage.getItem('alfred.voice') || 'alfred',
};

// DOM refs
const refs = {};

function init() {
  cacheRefs();
  bindGlobalEvents();
  initViews();
  setupKeyboardShortcuts();
  checkVoicePermission();
}

function cacheRefs() {
  refs.app = document.getElementById('app') || document.body;
  refs.nav = document.querySelector('.nav');
  refs.voiceGate = document.getElementById('voiceGate');
}

function bindGlobalEvents() {
  // Tab navigation
  document.querySelectorAll('.nav button').forEach(btn => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.view;
      if (view) switchView(view);
    });
  });

  // Voice gate enable
  const enableVoiceBtn = document.getElementById('enableVoiceBtn');
  if (enableVoiceBtn) {
    enableVoiceBtn.addEventListener('click', enableVoice);
  }

  // Speech toggle
  const speechToggle = document.getElementById('speechOn');
  if (speechToggle) {
    speechToggle.addEventListener('change', (e) => {
      state.speechOn = e.target.checked;
      localStorage.setItem('alfred.speech', e.target.checked ? 'on' : 'off');
    });
    speechToggle.checked = state.speechOn;
  }

  // Voice selector
  const voiceSel = document.getElementById('voiceSel');
  if (voiceSel) {
    voiceSel.addEventListener('change', (e) => {
      state.currentVoice = e.target.value;
      localStorage.setItem('alfred.voice', e.target.value);
    });
  }

  // Test voice button
  const testVoiceBtn = document.querySelector('button[onclick="testVoice()"]');
  if (testVoiceBtn) {
    testVoiceBtn.addEventListener('click', testVoice);
  }

  // Sample command buttons
  document.querySelectorAll('.quiet-actions button').forEach(btn => {
    btn.addEventListener('click', () => {
      const cmd = btn.getAttribute('onclick')?.match(/runTask\('([^']+)'\)/)?.[1];
      if (cmd) {
        const input = document.getElementById('composerInput') || document.getElementById('commandInput');
        if (input) {
          input.value = cmd;
          input.dispatchEvent(new Event('input'));
          const form = input.closest('form');
          if (form) form.dispatchEvent(new Event('submit'));
        }
      }
    });
  });

  // Replay last reply
  const replayBtn = document.querySelector('button[onclick="speak(lastAlfred)"]');
  if (replayBtn) {
    replayBtn.addEventListener('click', () => {
      if (window.lastAlfred && state.speechOn) {
        events.emit('tts:speak', window.lastAlfred);
      }
    });
  }
}

function initViews() {
  // Create chat view in the home tab
  const homeTab = document.getElementById('home');
  if (homeTab) {
    // Clear existing content
    homeTab.innerHTML = '';
    chatView = createChatView(homeTab, api, events);
    views.chat = chatView;
  }

  // Initialize other views when needed (lazy)
  // views.email = null;
  // views.briefings = null;
}

function switchView(viewName) {
  // Update nav
  document.querySelectorAll('.nav button').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.view === viewName);
  });

  // Update tab panels
  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.toggle('active', panel.id === viewName);
  });

  currentView = viewName;

  // Lazy init views
  if (viewName === 'email' && !views.email) {
    initEmailView();
  } else if (viewName === 'briefings' && !views.briefings) {
    initBriefingsView();
  }

  // Focus composer in chat view
  if (viewName === 'chat' && chatView) {
    setTimeout(() => chatView.focus(), 50);
  }
}

function initEmailView() {
  // TODO: Implement email view
  const tab = document.getElementById('email');
  if (tab) {
    tab.innerHTML = `
      <div class="panel-head"><h2>Email</h2><span>Gmail integration</span></div>
      <div class="card" style="padding: 40px; text-align: center; color: var(--muted);">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin-bottom: 16px; opacity: 0.5;">
          <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
          <polyline points="22,6 12,13 2,6"/>
        </svg>
        <p>Email view coming soon</p>
        <p style="font-size: 12px; margin-top: 8px;">Requires ALFRED_EMAIL_ENABLED=true and Gmail credentials</p>
      </div>
    `;
  }
}

function initBriefingsView() {
  // TODO: Implement briefings view
  const tab = document.getElementById('briefings');
  if (tab) {
    tab.innerHTML = `
      <div class="panel-head"><h2>Briefings</h2><span>Scheduled & random nudges</span></div>
      <div class="card" style="padding: 40px; text-align: center; color: var(--muted);">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin-bottom: 16px; opacity: 0.5;">
          <circle cx="12" cy="12" r="10"/>
          <polyline points="12 6 12 12 16 14"/>
        </svg>
        <p>Briefings view coming soon</p>
        <p style="font-size: 12px; margin-top: 8px;">Requires ALFRED_BRIEFING_ENABLED=true</p>
      </div>
    `;
  }
}

function setupKeyboardShortcuts() {
  document.addEventListener('keydown', (e) => {
    // Global shortcuts
    if (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT') return;

    // Cmd/Ctrl + K = focus composer
    if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
      e.preventDefault();
      if (chatView) chatView.focus();
    }

    // Numbers 1-4 for tab switching
    if (e.key >= '1' && e.key <= '4' && !(e.metaKey || e.ctrlKey || e.altKey)) {
      const tabs = ['chat', 'workflow', 'agents', 'systems'];
      const idx = parseInt(e.key, 10) - 1;
      if (tabs[idx]) switchView(tabs[idx]);
    }
  });
}

function checkVoicePermission() {
  // Show voice gate if not unlocked
  if (!state.voiceUnlocked && refs.voiceGate) {
    refs.voiceGate.classList.remove('hidden');
  }
}

function enableVoice() {
  state.voiceUnlocked = true;
  if (refs.voiceGate) refs.voiceGate.classList.add('hidden');

  // Resume audio context if needed
  if (window.audioContext && window.audioContext.state === 'suspended') {
    window.audioContext.resume();
  }

  // Play test utterance
  if (state.speechOn) {
    events.emit('tts:speak', "Alfred is ready.");
  }
}

function testVoice() {
  if (state.speechOn) {
    events.emit('tts:speak', "This is Alfred. How does this voice sound?");
  }
}

// TTS event handler
events.on('tts:speak', async (text) => {
  if (!state.speechOn || !text) return;

  try {
    // Try Kokoro TTS first
    const response = await api.speak(text, state.currentVoice, 1.0);
    if (response instanceof Blob) {
      const audioUrl = URL.createObjectURL(response);
      const audio = new Audio(audioUrl);
      audio.onended = () => URL.revokeObjectURL(audioUrl);
      await audio.play().catch(() => {
        state.voiceUnlocked = false;
        if (refs.voiceGate) refs.voiceGate.classList.remove('hidden');
      });
      return;
    }
  } catch (e) {
    console.warn('Kokoro TTS failed, falling back to browser TTS:', e);
  }

  // Fallback to browser speechSynthesis
  if ('speechSynthesis' in window) {
    try {
      speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = 'en-GB';
      utterance.rate = 1;
      utterance.pitch = 0.95;

      // Try to use selected voice
      const voices = speechSynthesis.getVoices();
      const selected = voices.find(v => v.name === state.currentVoice);
      if (selected) utterance.voice = selected;

      speechSynthesis.speak(utterance);
    } catch (e) {
      console.error('Browser TTS failed:', e);
    }
  }
});

// Load voices for browser TTS
if ('speechSynthesis' in window) {
  speechSynthesis.onvoiceschanged = () => {
    const sel = document.getElementById('voiceSel');
    if (sel) {
      const voices = speechSynthesis.getVoices().filter(v => /^en/i.test(v.lang));
      const saved = localStorage.getItem('alfred.voice');
      const current = voices.find(v => v.name === saved) || voices.find(v => /en[-_]GB/i.test(v.lang)) || voices[0];
      if (current) {
        sel.innerHTML = voices.map(v =>
          `<option value="${v.name}"${v.name === current.name ? ' selected' : ''}>${v.name} (${v.lang})</option>`
        ).join('');
        sel.value = current.name;
        state.currentVoice = current.name;
      }
    }
  };
}

// Expose globally for inline handlers
window.alfredApp = {
  switchView,
  enableVoice,
  testVoice,
  state,
  events,
  api,
  get chatView() { return chatView; },
};

// Auto-init when DOM ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}

// Handle page visibility for neural network
document.addEventListener('visibilitychange', () => {
  if (chatView && chatView.neuralNet) {
    if (document.hidden) {
      chatView.neuralNet.pause();
    } else {
      chatView.neuralNet.start();
    }
  }
});

export { init, switchView, state, events, api };