/** Build a local service URL on the same host as the page.

`localhost` and `127.0.0.1` are different sites. A login cookie set by
`http://localhost:5000` is not sent back from a page opened at
`http://127.0.0.1:5300`, so the session check fails after a successful login.
*/
export function localServiceUrl(port, path = '') {
  const host =
    typeof window !== 'undefined' && window.location.hostname
      ? window.location.hostname
      : 'localhost'
  return `http://${host}:${port}${path}`
}
