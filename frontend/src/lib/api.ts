export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type FastApiDetail = string | { msg: string }[] | undefined

function messageFrom(detail: FastApiDetail, status: number): string {
  if (typeof detail === 'string') return detail
  // FastAPI validation errors arrive as a list, one entry per invalid field.
  if (Array.isArray(detail) && detail.length > 0) return detail.map((d) => d.msg).join(' ')
  return status >= 500 ? 'Something went wrong on the server. Try again.' : 'Request failed.'
}

/** JSON in and out. A FormData body (a file upload) is sent as-is, and the browser sets its type. */
export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const json = options.body !== undefined && !(options.body instanceof FormData)
  let response: Response
  try {
    response = await fetch(path, {
      method: options.method ?? 'GET',
      credentials: 'same-origin',
      headers: json ? { 'Content-Type': 'application/json' } : undefined,
      body: json ? JSON.stringify(options.body) : (options.body as FormData | undefined),
    })
  } catch {
    throw new ApiError(0, "Can't reach the server. Check that the backend is running.")
  }

  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => undefined)
  if (!response.ok) throw new ApiError(response.status, messageFrom(data?.detail, response.status))
  return data as T
}
