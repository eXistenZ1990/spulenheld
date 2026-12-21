export type SessionUser = { username: string; role: string };

/**
 * The user the page shows and whether their session ended while it was open.
 *
 * A session that ends under an open page asks for the password again over
 * it, so open forms keep their input; only a page that never had a user, or
 * an installation that needs a new admin, shows the sign-in page.
 */
export function signedIn(
  current: SessionUser | null | undefined,
  last: SessionUser | undefined,
  setup: boolean,
): { user: SessionUser | undefined; lost: boolean } {
  if (current) return { user: current, lost: false };
  if (last && !setup) return { user: last, lost: true };
  return { user: undefined, lost: false };
}
