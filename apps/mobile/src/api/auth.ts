/**
 * 登录态管理。
 *
 * token 存储：
 * - access_token：短有效期 JWT；
 * - refresh_token：长有效期随机串，服务端只存哈希；
 * - 小程序/H5 都用 uni storage 保存，重启后自动恢复。
 */

import { apiErrorMessage } from "./error";
import type { AuthResponse } from "./types";

const API_BASE =
  import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000/api/v1";

const ACCESS_KEY = "recipe_access_token";
const REFRESH_KEY = "recipe_refresh_token";
const USER_KEY = "recipe_auth_user";

let refreshing: Promise<boolean> | null = null;

/** 读取 access token。 */
export function getAccessToken(): string {
  return uni.getStorageSync(ACCESS_KEY) || "";
}

/** 读取 refresh token。 */
export function getRefreshToken(): string {
  return uni.getStorageSync(REFRESH_KEY) || "";
}

/** 是否已有登录态（access 或 refresh 任一存在）。 */
export function isLoggedIn(): boolean {
  return Boolean(getAccessToken() || getRefreshToken());
}

/** 保存登录返回的 token 和用户摘要。 */
function storeAuth(data: AuthResponse) {
  uni.setStorageSync(ACCESS_KEY, data.access_token);
  uni.setStorageSync(REFRESH_KEY, data.refresh_token);
  uni.setStorageSync(USER_KEY, data.user);
}

/** 清空本地登录态。 */
export function clearTokens() {
  uni.removeStorageSync(ACCESS_KEY);
  uni.removeStorageSync(REFRESH_KEY);
  uni.removeStorageSync(USER_KEY);
}

/** 读取本地缓存的用户摘要。 */
export function getStoredUser(): AuthResponse["user"] | null {
  const value = uni.getStorageSync(USER_KEY);
  return value ? (value as AuthResponse["user"]) : null;
}

/** 调 /auth/* 接口，不自动附加 access token。 */
function authRequest<T>(path: string, data: Record<string, unknown>): Promise<T> {
  return new Promise((resolve, reject) => {
    uni.request({
      url: `${API_BASE}${path}`,
      method: "POST",
      data,
      timeout: 15000,
      header: { "Content-Type": "application/json" },
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as T);
        } else {
          reject(new Error(apiErrorMessage(res.data, res.statusCode)));
        }
      },
      fail: (err) => reject(new Error(err.errMsg || "网络异常")),
    });
  });
}

/** 邮箱登录。 */
export async function loginEmail(email: string, password: string): Promise<AuthResponse> {
  const data = await authRequest<AuthResponse>("/auth/login", { email, password });
  storeAuth(data);
  return data;
}

/** 邮箱注册。 */
export async function registerEmail(
  email: string,
  password: string,
  nickname?: string,
): Promise<AuthResponse> {
  const data = await authRequest<AuthResponse>("/auth/register", {
    email,
    password,
    nickname,
  });
  storeAuth(data);
  return data;
}

/** 微信小程序静默登录：wx.login code 换 token。 */
export async function loginWechat(): Promise<AuthResponse> {
  const code = await new Promise<string>((resolve, reject) => {
    uni.login({
      provider: "weixin",
      success: (res) => {
        if (res.code) resolve(res.code);
        else reject(new Error("微信登录失败"));
      },
      fail: (err) => reject(new Error(err.errMsg || "微信登录失败")),
    });
  });
  const data = await authRequest<AuthResponse>("/auth/wechat/mp", { code });
  storeAuth(data);
  return data;
}

/** 刷新 access token；并发调用会复用同一个 Promise。 */
export function refreshAccessToken(): Promise<boolean> {
  if (refreshing) return refreshing;
  refreshing = (async () => {
    const refreshToken = getRefreshToken();
    if (!refreshToken) return false;
    try {
      const data = await authRequest<AuthResponse>("/auth/refresh", {
        refresh_token: refreshToken,
      });
      storeAuth(data);
      return true;
    } catch {
      clearTokens();
      return false;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

/** 确保已登录：有 refresh 就续期；小程序没有登录态时静默 wx.login。 */
export async function ensureLogin(): Promise<boolean> {
  if (getAccessToken()) return true;
  if (getRefreshToken()) {
    const ok = await refreshAccessToken();
    if (ok) return true;
  }

  // #ifdef MP-WEIXIN
  try {
    await loginWechat();
    return true;
  } catch {
    return false;
  }
  // #endif

  // #ifdef H5
  return false;
  // #endif
}

/** 退出登录：撤销 refresh token，清本地。 */
export async function logout(): Promise<void> {
  const refreshToken = getRefreshToken();
  if (refreshToken) {
    try {
      await authRequest("/auth/logout", { refresh_token: refreshToken });
    } catch {
      // 服务端不可达也继续清本地。
    }
  }
  clearTokens();
}
