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

/**
 * The role whose actions the page offers.
 *
 * A connection drop keeps the role of an open page, because dropping it would
 * unmount open forms. Only a page that was loaded offline is read-only.
 */
export function pageRole(
  user: SessionUser | undefined,
  last: SessionUser | undefined,
  saved: boolean,
): string {
  return (saved ? last : user)?.role ?? "reader";
}
