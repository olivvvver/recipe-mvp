/** 把后端错误结构转成可读中文。 */
export function apiErrorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown })?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item as { msg?: string })?.msg)
      .filter(Boolean);
    if (messages.length) return messages.join("；");
  }
  return `请求失败（${status}）`;
}
