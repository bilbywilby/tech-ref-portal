export const SLUG_PATTERN = /^[a-z0-9][a-z0-9_-]{1,63}$/;

export const VALID_EPISODE_OUTCOMES = [
  "approved",
  "denied",
  "pending_review",
  "appealed",
  "resolved",
] as const;

export type EpisodeOutcome = (typeof VALID_EPISODE_OUTCOMES)[number];

export function isValidSlug(value: string): boolean {
  return SLUG_PATTERN.test(value);
}

export function isValidOutcome(value: string): value is EpisodeOutcome {
  return (VALID_EPISODE_OUTCOMES as readonly string[]).includes(value);
}
