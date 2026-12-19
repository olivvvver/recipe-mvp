/**
 * uni-app 请求封装。
 *
 * 自动附加 access token；遇到 401 时尝试 refresh 一次，
 * refresh 失败则清空登录态并抛出“请先登录”。
 */

import {
  clearTokens,
  getAccessToken,
  refreshAccessToken,
} from "./auth";
import { apiErrorMessage } from "./error";
import type {
  AppConfig,
  FavoriteStatus,
  FeedResponse,
  Household,
  Ingredient,
  IngredientTemplates,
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

/** 发一次原始请求，不处理 401。 */
function rawRequest<T>(
  path: string,
  method: Method,
  data?: Record<string, unknown>,
): Promise<{ statusCode: number; data: T }> {
  return new Promise((resolve, reject) => {
    const token = getAccessToken();
    const header: Record<string, string> = { "Content-Type": "application/json" };
    if (token) header.Authorization = `Bearer ${token}`;
    uni.request({
      url: `${API_BASE}${path}`,
      method,
      data,
      timeout: 15000,
      header,
      success: (res) => {
        resolve({ statusCode: res.statusCode, data: res.data as T });
      },
      fail: (err) => reject(new Error(err.errMsg || "网络异常，请检查后端是否启动")),
    });
  });
}

/**
 * 发起一次业务请求。
 * 401 时先刷新 token 再重试一次；仍失败则清空登录态。
 */
async function request<T>(
  path: string,
  method: Method = "GET",
  data?: Record<string, unknown>,
): Promise<T> {
  let res = await rawRequest<T>(path, method, data);
  if (res.statusCode === 401 && !path.startsWith("/auth/")) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      res = await rawRequest<T>(path, method, data);
    } else {
      clearTokens();
      throw new Error("请先登录");
    }
  }
  if (res.statusCode >= 200 && res.statusCode < 300) {
    return res.data;
  }
  throw new Error(apiErrorMessage(res.data, res.statusCode));
}

/** 把对象拼成查询字符串，自动跳过空值。 */
function query(params: Record<string, string | number | undefined>): string {
  const pairs = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  return pairs.length ? `?${pairs.join("&")}` : "";
}

/** 业务接口集合；页面只调用这里的方法。 */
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
    return request<RecipeCard[]>(`/recipes/search${query({ q, limit })}`);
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

  /** 新增位置。 */
  createLocation(data: { name: string; type: string; sort_order?: number }) {
    return request<Location>("/locations", "POST", data);
  },

  /** 修改位置。 */
  updateLocation(id: string, data: { name?: string; type?: string; sort_order?: number }) {
    return request<Location>(`/locations/${id}`, "PATCH", data);
  },

  /** 删除位置。 */
  deleteLocation(id: string) {
    return request<{ ok: boolean }>(`/locations/${id}`, "DELETE");
  },

  /** 搜索食材（公共 + 当前家庭私有）。 */
  ingredients(q = "", limit = 20) {
    return request<Ingredient[]>(`/ingredients${query({ q: q || undefined, limit })}`);
  },

  /** 获取食材的保质期/数量模板。 */
  ingredientTemplates(id: string) {
    return request<IngredientTemplates>(`/ingredients/${id}/templates`);
  },

  /** 创建家庭私有食材；公共重名会直接返回公共食材。 */
  createPrivateIngredient(data: { name: string; category?: string; default_unit?: string | null }) {
    return request<Ingredient>("/ingredients/private", "POST", data);
  },

  /** 新增库存批次。 */
  createBatch(data: Record<string, unknown>) {
    return request<InventoryItem>("/inventory/batches", "POST", data);
  },

  /** 获取单个批次详情。 */
  batch(id: string) {
    return request<InventoryItem>(`/inventory/batches/${id}`);
  },

  /** 修改批次：数量/位置/到期日/备注。 */
  updateBatch(id: string, data: Record<string, unknown>) {
    return request<InventoryItem>(`/inventory/batches/${id}`, "PATCH", data);
  },

  /** 开封批次。 */
  openBatch(id: string, data: { opened_at?: string; after_opening_days?: number }) {
    return request<InventoryItem>(`/inventory/batches/${id}/open`, "POST", data);
  },

  /** 用完批次。 */
  finishBatch(id: string) {
    return request<InventoryItem>(`/inventory/batches/${id}/finish`, "POST");
  },

  /** 报废批次。 */
  discardBatch(id: string) {
    return request<InventoryItem>(`/inventory/batches/${id}/discard`, "POST");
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
