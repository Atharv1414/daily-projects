/** Calls the server. Throws an Error whose message can be shown, with `fields` and `status` when there are any. */
export async function api(path, { method = 'GET', body } = {}) {
  let res
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: method === 'GET' ? {} : { 'Content-Type': 'application/json' },
      body: method === 'GET' ? undefined : JSON.stringify(body ?? {}),
    })
  } catch {
    throw Object.assign(new Error('We can’t reach the café’s website. Check your connection and try again.'), { offline: true })
  }
  const data = await res.json().catch(() => null)
  if (!res.ok || data === null) throw Object.assign(new Error(data?.error ?? 'Something went wrong. Please try again.'), { fields: data?.fields, status: res.status })
  return data
}
