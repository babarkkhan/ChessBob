/** A two-player countdown based on elapsed monotonic time, independent of UI ticks. */
export class ChessClock {
  constructor(milliseconds, now = () => performance.now()) {
    this.now = now;
    this.remaining = { w: milliseconds, b: milliseconds };
    this.active = 'w';
    this.startedAt = now();
  }

  read(at = this.now()) {
    const remaining = { ...this.remaining };
    if (this.active && this.startedAt !== null) {
      remaining[this.active] = Math.max(0, remaining[this.active] - (at - this.startedAt));
    }
    return { ...remaining, active: this.active, paused: !!this.active && this.startedAt === null };
  }

  /** A move or takeback changes the running side. Time already spent stays spent. */
  switchTo(side, at = this.now()) {
    const { w, b, paused } = this.read(at);
    this.remaining = { w, b };
    this.active = side;
    this.startedAt = paused ? null : at;
  }

  togglePause(at = this.now()) {
    if (!this.active) return;
    if (this.startedAt === null) {
      this.startedAt = at;
    } else {
      const { w, b } = this.read(at);
      this.remaining = { w, b };
      this.startedAt = null;
    }
  }

  stop(at = this.now()) {
    const { w, b } = this.read(at);
    this.remaining = { w, b };
    this.active = null;
    this.startedAt = null;
  }
}

export function formatClock(milliseconds) {
  const seconds = Math.ceil(milliseconds / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
