export function useApi() {
  const base = useRuntimeConfig().public.apiBase.replace(/\/$/, '')
  const url = (path: string) => `${base}${path}`
  const request = <T>(path: string, options?: Parameters<typeof $fetch<T>>[1]) => $fetch<T>(url(path), options)
  return { url, request }
}
