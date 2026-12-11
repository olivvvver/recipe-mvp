/**
 * uni-app 请求封装。
 *
 * 统一处理：
 * - API 基础地址（VITE_API_BASE）；
 * - JSON 请求头、超时；
 * - 2xx 成功返回、非 2xx 抛出可读错误；
 * - 查询参数拼接。
 */

import type {
  AppConfig,
  FavoriteStatus,
  FeedResponse,
  Household,
  InventoryItem,
  Location,
  RecipeCard,
  RecipeDetail,
  Recommendation,
} from "./types";

/** 后端地址；本地默认 8000 端口，正式环境用 .env 覆盖。 */
const API_BASE =
  import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000/api/v1";

type Method = "GET" | "POST" | "PATCH" | "DELETE";

/**
 * 发起一次请求。
 * @param path 以 / 开头的接口路径
 * @param method HTTP 方法
 * @param data POST/PATCH 的 JSON body
 */
function request<T>(
  path: string,
  method: Method = "GET",
  data?: Record<string, unknown>,
): Promise<T> {
  return new Promise((resolve, reject) => {
    uni.request({
      url: `${API_BASE}${path}`,
      method,
      data,
      timeout: 15000,
      header: { "Content-Type": "application/json" },
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as T);
        } else {
          const detail = (res.data as { detail?: string })?.detail;
          reject(new Error(detail || `请求失败（${res.statusCode}）`));
        }
      },
      fail: (err) => reject(new Error(err.errMsg || "网络异常，请检查后端是否启动")),
    });
  });
}

/** 把对象拼成查询字符串，自动跳过空值。 */
function query(params: Record<string, string | number | undefined>): string {
  const pairs = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  return pairs.length ? `?${pairs.join("&")}` : "";
}

/**
 * 业务接口集合。
 * 页面只调用这里的方法，不直接写 URL。
 */
export const api = {
  /** 广场菜单：加权随机 + 分页。 */
  feed(params: { limit?: number; cursor?: string | null; category?: string; q?: string }) {
    return request<FeedResponse>(
      `/feed/recipes${query({
        limit: params.limit ?? 12,
        cursor: params.cursor ?? undefined,
        category: params.category || undefined,
        q: params.q || undefined,
      })}`,
    );
  },

  /** 菜谱详情。 */
  recipe(id: string) {
    return request<RecipeDetail>(`/recipes/${id}`);
  },

  /** 普通菜谱列表。 */
  recipes(params: { q?: string; category?: string; limit?: number; offset?: number } = {}) {
    return request<RecipeCard[]>(`/recipes${query(params)}`);
  },

  /** 标签/食材搜索：多个词按 AND 匹配。 */
  searchRecipes(q: string, limit = 20) {
    return request<RecipeCard[]>(
      `/recipes/search${query({ q, limit })}`,
    );
  },

  /** 按库存推荐。 */
  recommendations(limit = 6) {
    return request<Recommendation[]>(`/recipes/recommendations?limit=${limit}`);
  },

  /** 我的收藏。 */
  favorites() {
    return request<RecipeCard[]>("/recipes/favorites");
  },

  /** 收藏。 */
  favorite(id: string) {
    return request<FavoriteStatus>(`/recipes/${id}/favorite`, "POST");
  },

  /** 取消收藏。 */
  unfavorite(id: string) {
    return request<FavoriteStatus>(`/recipes/${id}/favorite`, "DELETE");
  },

  /** 库存列表。 */
  inventory(params: { status?: string; location_id?: string; q?: string } = {}) {
    return request<InventoryItem[]>(`/inventory${query(params)}`);
  },

  /** 临期清单。 */
  expiring(days = 7) {
    return request<InventoryItem[]>(`/inventory/expiring?days=${days}`);
  },

  /** 位置列表。 */
  locations() {
    return request<Location[]>("/locations");
  },

  /** 当前家庭。 */
  household() {
    return request<Household>("/households/current");
  },

  /** 功能开关。 */
  config() {
    return request<AppConfig>("/config");
  },
};
