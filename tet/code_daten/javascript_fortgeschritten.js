export function createEventBus() {
  const listener = new Map();
  return {
    on(name, callback) {
      const callbacks = listener.get(name) ?? new Set();
      callbacks.add(callback);
      listener.set(name, callbacks);
      return () => callbacks.delete(callback);
    },
    emit(name, value) {
      for (const callback of listener.get(name) ?? []) callback(value);
    }
  };
}

export async function retry(operation, attempts = 3) {
  let lastError;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try { return await operation(); }
    catch (error) { lastError = error; }
  }
  throw lastError;
}
