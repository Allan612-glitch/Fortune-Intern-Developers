const maxAttempts = 3;
const longestWait = 10_000;
const busyStatuses = new Set([429, 502, 503, 504]);

/** How long to wait before trying again, or null when the answer should be shown as it is. */
export function retryDelay(status: number | null, retryAfter: string | null, attempt: number, random = Math.random()) {
  if (attempt >= maxAttempts || (status !== null && !busyStatuses.has(status))) return null;
  const requested = Number(retryAfter ?? "") * 1000 || 0;
  if (requested > longestWait || (status === 429 && !requested)) return null;
  // The random part spreads students out, so they do not all come back in the same second.
  return Math.max(requested, 500 * 2 ** attempt) + random * 1500;
}

/** Sends a request that is safe to repeat, trying again when the server is briefly busy. */
export async function fetchWithRetry(send: () => Promise<Response>): Promise<Response> {
  for (let attempt = 1; ; attempt += 1) {
    let response: Response | null = null;
    let failure: unknown;
    try {
      response = await send();
      if (response.ok) return response;
    } catch (error) {
      failure = error;
    }
    const delay = retryDelay(response?.status ?? null, response?.headers.get("Retry-After") ?? null, attempt);
    if (delay === null || (!response && !navigator.onLine)) {
      if (response) return response;
      throw failure;
    }
    await new Promise((resolve) => setTimeout(resolve, delay));
  }
}
