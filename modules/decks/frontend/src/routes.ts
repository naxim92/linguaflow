// Path routes (D-036): welcome at `/`, card practice at `/sessions/{sessionId}`,
// progress history at `/progress`. The static server falls back to index.html.

export type Route =
  { screen: 'start' } | { screen: 'practice'; sessionId: string } | { screen: 'progress' };

const SESSION_ROUTE = /^\/sessions\/([^/]+)\/?$/;

export function parseRoute(pathname: string): Route {
  const session = SESSION_ROUTE.exec(pathname);
  if (session?.[1]) return { screen: 'practice', sessionId: decodeURIComponent(session[1]) };
  if (pathname === '/progress' || pathname === '/progress/') return { screen: 'progress' };
  return { screen: 'start' };
}

export function routePath(route: Route): string {
  switch (route.screen) {
    case 'practice':
      return `/sessions/${encodeURIComponent(route.sessionId)}`;
    case 'progress':
      return '/progress';
    default:
      return '/';
  }
}

/** Client-side navigation: updates the address and notifies `popstate` listeners. */
export function navigate(path: string): void {
  if (window.location.pathname === path) return;
  window.history.pushState(null, '', path);
  window.dispatchEvent(new PopStateEvent('popstate'));
}
