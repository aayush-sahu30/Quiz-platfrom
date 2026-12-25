// The server sends its own clock with every question. We keep the offset between the server
// clock and this device's clock, so a wrong phone clock cannot change the countdown.
export function createClock() {
  let offset = -Infinity;
  return {
    reset() {
      offset = -Infinity;
    },
    // Messages arrive after a delay, so the LARGEST offset seen is the most accurate.
    update(serverNow) {
      offset = Math.max(offset, serverNow - Date.now());
    },
    now() {
      return Date.now() + (Number.isFinite(offset) ? offset : 0);
    },
    remaining(deadline) {
      return Math.max(0, deadline - this.now());
    },
  };
}
