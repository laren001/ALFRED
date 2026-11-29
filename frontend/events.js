/**
 * Tiny Event Emitter — ALFRED Frontend
 * Zero dependencies, ~100 bytes gzipped
 */

export class EventEmitter {
  constructor() {
    this._events = new Map();
    this._onceEvents = new Map();
  }

  on(event, listener) {
    if (!this._events.has(event)) this._events.set(event, new Set());
    this._events.get(event).add(listener);
    return () => this.off(event, listener); // Return unsubscribe function
  }

  once(event, listener) {
    if (!this._onceEvents.has(event)) this._onceEvents.set(event, new Set());
    this._onceEvents.get(event).add(listener);
    return () => this.off(event, listener);
  }

  off(event, listener) {
    this._events.get(event)?.delete(listener);
    this._onceEvents.get(event)?.delete(listener);
  }

  emit(event, ...args) {
    // Regular listeners
    this._events.get(event)?.forEach(listener => {
      try { listener(...args); } catch (e) { console.error(`Event error [${event}]:`, e); }
    });

    // Once listeners
    const onceListeners = this._onceEvents.get(event);
    if (onceListeners) {
      onceListeners.forEach(listener => {
        try { listener(...args); } catch (e) { console.error(`Once event error [${event}]:`, e); }
      });
      this._onceEvents.delete(event);
    }
  }

  removeAllListeners(event) {
    if (event) {
      this._events.delete(event);
      this._onceEvents.delete(event);
    } else {
      this._events.clear();
      this._onceEvents.clear();
    }
  }

  listenerCount(event) {
    return (this._events.get(event)?.size || 0) + (this._onceEvents.get(event)?.size || 0);
  }
}

/**
 * Global event bus for cross-module communication
 */
export const bus = new EventEmitter();

// Convenience methods
export const on = (event, listener) => bus.on(event, listener);
export const once = (event, listener) => bus.once(event, listener);
export const off = (event, listener) => bus.off(event, listener);
export const emit = (event, ...args) => bus.emit(event, ...args);