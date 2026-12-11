<script setup lang="ts">
import { ref } from "vue";
import { onLoad, onPullDownRefresh, onReachBottom } from "@dcloudio/uni-app";
import RecipeCard from "../../components/RecipeCard.vue";
import { api } from "../../api/client";
import type { AppConfig, RecipeCard as RecipeCardType } from "../../api/types";

// 广场分类、当前分类、列表和分页游标。
const categories = ["全部", "素菜", "荤菜", "主食", "汤羹", "早餐", "水产"];
const activeCategory = ref("全部");
const items = ref<RecipeCardType[]>([]);
const favorites = ref<Set<string>>(new Set());
const cursor = ref<string | null>(null);
const loading = ref(false);
const loadingMore = ref(false);
const error = ref("");
const config = ref<AppConfig | null>(null);

// 搜索状态：输入框、结果、是否处于搜索模式。
const searchQuery = ref("");
const searchResults = ref<RecipeCardType[]>([]);
const searching = ref(false);
const searchLoading = ref(false);
const searchError = ref("");

/** 加载当前用户的收藏，用来渲染卡片上的红心。 */
async function loadFavorites() {
  try {
    const list = await api.favorites();
    favorites.value = new Set(list.map((item) => item.id));
  } catch {
    // Favorites need the demo seed; browsing should still work without them.
  }
}

/** 加载广场列表；reset=true 时替换列表，否则追加下一页。 */
async function load(reset = true) {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const res = await api.feed({
      limit: 12,
      cursor: reset ? null : cursor.value,
      category: activeCategory.value === "全部" ? undefined : activeCategory.value,
    });
    if (reset) items.value = res.items;
    else items.value = items.value.concat(res.items);
    cursor.value = res.next_cursor;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
    if (reset) uni.stopPullDownRefresh();
  }
}

// 首次进入：先加载广场，再异步补收藏状态和功能开关。
onLoad(async () => {
  await load();
  loadFavorites();
  try {
    config.value = await api.config();
  } catch {
    // Non-blocking.
  }
});

// 下拉刷新：重新随机一批。
onPullDownRefresh(() => load(true));

// 触底：有下一页游标时追加加载。
onReachBottom(() => {
  if (!cursor.value || loading.value) return;
  loadingMore.value = true;
  load(false).finally(() => {
    loadingMore.value = false;
  });
});

/** 切换分类；如果正在搜索，先退出搜索模式。 */
function selectCategory(category: string) {
  if (searching.value) clearSearch();
  if (activeCategory.value === category) return;
  activeCategory.value = category;
  cursor.value = null;
  load(true);
}

/** 输入框变化：同步到搜索词。 */
function onSearchInput(e: { detail: { value: string } }) {
  searchQuery.value = e.detail.value;
}

/** 执行搜索：空词时回到广场；有词时调用标签/食材搜索接口。 */
async function runSearch() {
  const q = searchQuery.value.trim();
  if (!q) {
    clearSearch();
    return;
  }
  searchLoading.value = true;
  searchError.value = "";
  searching.value = true;
  try {
    searchResults.value = await api.searchRecipes(q);
  } catch (e) {
    searchResults.value = [];
    searchError.value = e instanceof Error ? e.message : "搜索失败";
  } finally {
    searchLoading.value = false;
  }
}

/** 清除搜索，回到广场信息流。 */
function clearSearch() {
  searchQuery.value = "";
  searchResults.value = [];
  searchError.value = "";
  searching.value = false;
}

/** 打开菜谱详情。 */
function openRecipe(id: string) {
  uni.navigateTo({ url: `/pages/recipe/detail?id=${id}` });
}

/** 收藏/取消收藏，并同步卡片上的收藏数。 */
async function toggleFavorite(recipe: RecipeCardType) {
  const isFav = favorites.value.has(recipe.id);
  try {
    const res = isFav ? await api.unfavorite(recipe.id) : await api.favorite(recipe.id);
    if (isFav) favorites.value.delete(recipe.id);
    else favorites.value.add(recipe.id);
    favorites.value = new Set(favorites.value);
    recipe.favorite_count = res.favorite_count;
  } catch (e) {
    const message = e instanceof Error ? e.message : "操作失败";
    if (message.includes("登录")) {
      uni.navigateTo({ url: "/pages/auth/login/index" });
      return;
    }
    uni.showToast({ title: message, icon: "none" });
  }
}
</script>

<template>
  <view class="page">
    <view class="hero">
      <text class="hero-title">菜单广场</text>
      <text class="hero-sub">不用录库存，先看看今天想吃什么</text>
    </view>

    <view class="search card">
      <text class="search-icon">⌕</text>
      <input
        class="search-input"
        :value="searchQuery"
        placeholder="搜食材或标签，如 番茄 鸡蛋、主食"
        placeholder-class="search-placeholder"
        confirm-type="search"
        @input="onSearchInput"
        @confirm="runSearch"
      />
      <text v-if="searchQuery" class="search-clear" @tap="clearSearch">×</text>
      <view class="search-btn" @tap="runSearch">搜索</view>
    </view>

    <view v-if="searching" class="search-panel">
      <view class="search-head">
        <text class="section-title">搜索结果</text>
        <text class="muted">{{ searchLoading ? "搜索中…" : `${searchResults.length} 道` }}</text>
      </view>

      <view v-if="searchError" class="empty card">
        <text>{{ searchError }}</text>
        <view class="btn-ghost retry" @tap="runSearch">重试</view>
      </view>

      <view v-else-if="!searchLoading && searchResults.length === 0" class="empty card">
        <text>没有找到同时包含这些食材/标签的菜谱</text>
        <text class="hint">试试少写一个词，或换用食材名，如「番茄 鸡蛋」</text>
      </view>

      <view v-else class="grid">
        <view v-for="recipe in searchResults" :key="recipe.id" class="grid-item">
          <RecipeCard
            :recipe="recipe"
            :favorited="favorites.has(recipe.id)"
            @open="openRecipe"
            @favorite="toggleFavorite"
          />
        </view>
      </view>

      <view class="search-back" @tap="clearSearch">← 清除搜索，回到广场</view>
    </view>

    <template v-else>
      <scroll-view class="chips" scroll-x :show-scrollbar="false">
        <view class="chips-inner">
          <view
            v-for="category in categories"
            :key="category"
            class="chip"
            :class="{ active: activeCategory === category }"
            @tap="selectCategory(category)"
          >{{ category }}</view>
        </view>
      </scroll-view>

      <view v-if="error" class="empty card">
        <text>{{ error }}</text>
        <view class="btn-ghost retry" @tap="load(true)">重新加载</view>
      </view>

      <view v-else-if="loading && items.length === 0" class="empty">
        <text>正在挑选菜单…</text>
      </view>

      <view v-else-if="items.length === 0" class="empty card">
        <text>这个分类还没有菜单</text>
      </view>

      <view v-else class="grid">
        <view v-for="recipe in items" :key="recipe.id" class="grid-item">
          <RecipeCard
            :recipe="recipe"
            :favorited="favorites.has(recipe.id)"
            @open="openRecipe"
            @favorite="toggleFavorite"
          />
        </view>
      </view>

      <view v-if="items.length > 0" class="list-end">
        <text v-if="loadingMore">正在加载更多…</text>
        <text v-else-if="!cursor" class="muted">已经逛完了，下拉刷新换一批</text>
        <text v-else class="muted">继续下滑，换一批菜单</text>
      </view>

      <view v-if="config && config.plaza_ads_enabled" class="ad-note">
        <text>广告位已预留（当前未接入广告 SDK）</text>
      </view>
    </template>
  </view>
</template>

<style scoped>
.search {
  display: flex;
  align-items: center;
  gap: 10rpx;
  padding: 14rpx 16rpx;
  margin-bottom: 18rpx;
}

.search-icon {
  color: #a79c8d;
  font-size: 32rpx;
  padding-left: 6rpx;
}

.search-input {
  flex: 1;
  font-size: 25rpx;
  min-width: 0;
}

.search-placeholder {
  color: #b3a99b;
}

.search-clear {
  color: #b3a99b;
  font-size: 34rpx;
  padding: 0 8rpx;
}

.search-btn {
  flex-shrink: 0;
  background: #24211e;
  color: #fff;
  border-radius: 999rpx;
  padding: 12rpx 24rpx;
  font-size: 23rpx;
}

.search-panel {
  padding-top: 2rpx;
}

.search-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}

.search-head .section-title {
  margin-top: 8rpx;
}

.hint {
  display: block;
  margin-top: 8rpx;
  color: #a29787;
  font-size: 21rpx;
}

.search-back {
  text-align: center;
  color: #e36a35;
  font-size: 23rpx;
  padding: 22rpx 0 10rpx;
}

.chips {
  margin: 0 -28rpx 16rpx;
  white-space: nowrap;
}

.chips-inner {
  display: inline-flex;
  gap: 14rpx;
  padding: 4rpx 28rpx 12rpx;
}

.chip {
  padding: 12rpx 24rpx;
  border-radius: 999rpx;
  background: #fffdf9;
  border: 1rpx solid #e7dfd4;
  color: #6f6659;
  font-size: 24rpx;
}

.chip.active {
  background: #24211e;
  border-color: #24211e;
  color: #fff;
}

.retry {
  margin: 24rpx auto 0;
  width: 220rpx;
}

.list-end {
  text-align: center;
  padding: 26rpx 0 10rpx;
  font-size: 23rpx;
}

.ad-note {
  margin-top: 20rpx;
  padding: 18rpx;
  border: 1rpx dashed #d9cfc0;
  border-radius: 16rpx;
  color: #a29787;
  font-size: 22rpx;
  text-align: center;
}
</style>
