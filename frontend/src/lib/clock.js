// The server sends its own clock with every question. We keep the offset between the server
// clock and this device's clock, so a wrong phone clock cannot change the countdown.
//
// There is intentionally NO reset() here. A previous version cleared the offset back to
// "uncorrected" on every reconnect, on the idea that a fresh correction would arrive right
// away in the next welcome message. In practice there can be a brief gap between the
// reconnect and that message arriving, during which the running countdown timer reads the
// UNCORRECTED device clock. A phone whose clock runs fast (a real, common case — a few tens
// of seconds of drift is normal) could see the time as already past the deadline during that
// gap, and auto-submit the student's currently-selected option as final before the real
// correction ever arrived. Simply never resetting avoids the gap entirely: update() only ever
// keeps the larger (more accurate) of the old and new offsets, so the last known-good
// correction keeps being used right up until an equally-good or better one replaces it.
export function createClock() {
  let offset = -Infinity;
  return {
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
