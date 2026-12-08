/** Fetch JSON from the local services. A failure carries the service's own message, else the fallback. */
export async function requestJson(url, options = {}, fallback = 'The service is unavailable right now.') {
  const response = await fetch(url, options);
  const body = await response.json().catch(() => undefined);
  if (!response.ok) throw new Error(body?.error || fallback);
  return body;
}
