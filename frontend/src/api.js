// 모든 요청은 같은 출처의 /api 로 보내고, nginx가 backend Service로 전달한다.
export async function api(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const detail = typeof body.detail === 'string' ? body.detail : '입력값을 확인하세요'
    throw new Error(`${res.status} ${detail}`)
  }
  return res.status === 204 ? null : res.json()
}
