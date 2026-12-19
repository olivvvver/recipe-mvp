<script setup lang="ts">
import { computed, ref } from "vue";
import { onPullDownRefresh, onShow } from "@dcloudio/uni-app";
import { ensureLogin } from "../../api/auth";
import { api } from "../../api/client";
import type { InventoryItem, Location } from "../../api/types";
import { daysClass, daysText } from "../../utils/presentation";

// 库存页数据：全部批次、临期批次、位置列表。
const items = ref<InventoryItem[]>([]);
const expiring = ref<InventoryItem[]>([]);
const locations = ref<Location[]>([]);
const activeLocation = ref("all");
const q = ref("");
const loading = ref(false);
const error = ref("");

// 按位置和关键词过滤库存。
const filtered = computed(() => {
  const keyword = q.value.trim();
  return items.value.filter((item) => {
    if (activeLocation.value !== "all" && item.location_id !== activeLocation.value) return false;
    if (keyword && !item.ingredient_name.includes(keyword)) return false;
    return true;
  });
});

// 把过滤后的库存按存放位置分组，页面按组渲染。
const groups = computed(() => {
  const map = new Map<string, InventoryItem[]>();
  for (const item of filtered.value) {
    const key = item.location_name || "未指定";
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(item);
  }
  return Array.from(map.entries()).map(([name, list]) => ({ name, list }));
});

// 已过期数量，用于顶部统计。
const expiredCount = computed(
  () => items.value.filter((item) => item.days_left !== null && item.days_left < 0).length,
);

/** 并行加载库存、临期清单和位置列表。 */
async function load() {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const [inv, exp, locs] = await Promise.all([
      api.inventory(),
      api.expiring(7),
      api.locations(),
    ]);
    items.value = inv;
    expiring.value = exp;
    locations.value = locs;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
    uni.stopPullDownRefresh();
  }
}

// 进入库存页先确保登录；未登录跳登录页，登录后返回会自动刷新。
onShow(async () => {
  if (!(await ensureLogin())) {
    uni.navigateTo({ url: "/pages/auth/login/index" });
    return;
  }
  load();
});
onPullDownRefresh(() => load());

/** 去新增批次页面。 */
function addFood() {
  uni.navigateTo({ url: "/pages/inventory/batch/index" });
}

/** 打开批次编辑页。 */
function openBatch(id: string) {
  uni.navigateTo({ url: `/pages/inventory/batch/index?id=${id}` });
}

/** 去位置管理页。 */
function goLocations() {
  uni.navigateTo({ url: "/pages/locations/index" });
}
</script>

<template>
  <view class="page">
    <view class="hero">
      <text class="hero-title">我的库存</text>
      <text class="hero-sub">按位置找东西，先吃快过期的</text>
    </view>

    <view class="summary card">
      <view class="summary-item">
        <text class="summary-num">{{ items.length }}</text>
        <text class="summary-label">在库</text>
      </view>
      <view class="summary-item">
        <text class="summary-num warn">{{ expiring.length }}</text>
        <text class="summary-label">7 天内到期</text>
      </view>
      <view class="summary-item">
        <text class="summary-num danger">{{ expiredCount }}</text>
        <text class="summary-label">已过期</text>
      </view>
      <view class="summary-add" @tap="addFood">＋ 添加</view>
    </view>

    <view class="search card">
      <text class="search-icon">⌕</text>
      <input
        class="search-input"
        :value="q"
        placeholder="搜食材，如 番茄、鸡蛋"
        placeholder-class="search-placeholder"
        @input="q = $event.detail.value"
      />
    </view>

    <scroll-view class="chips" scroll-x :show-scrollbar="false">
      <view class="chips-inner">
        <view
          class="chip"
          :class="{ active: activeLocation === 'all' }"
          @tap="activeLocation = 'all'"
        >全部位置</view>
        <view
          v-for="loc in locations"
          :key="loc.id"
          class="chip"
          :class="{ active: activeLocation === loc.id }"
          @tap="activeLocation = loc.id"
        >{{ loc.name }}</view>
      </view>
    </scroll-view>

    <view class="location-manage" @tap="goLocations">
      <text>管理位置</text>
      <text class="link">位置管理 ›</text>
    </view>

    <view v-if="error" class="empty card">
      <text>{{ error }}</text>
      <view class="btn-ghost retry" @tap="load">重新加载</view>
    </view>

    <view v-else-if="loading && items.length === 0" class="empty">
      <text>正在整理库存…</text>
    </view>

    <view v-else-if="groups.length === 0" class="empty card">
      <text>这个位置还没有食材</text>
      <view class="btn-primary retry" @tap="addFood">添加第一样</view>
    </view>

    <view v-for="group in groups" :key="group.name" class="group">
      <view class="group-head">
        <text class="group-name">{{ group.name }}</text>
        <text class="group-count">{{ group.list.length }} 样</text>
      </view>
      <view class="list card">
        <view v-for="item in group.list" :key="item.id" class="row" @tap="openBatch(item.id)">
          <view class="row-main">
            <text class="row-name">{{ item.ingredient_name }}</text>
            <text class="row-meta">{{ item.quantity }}{{ item.unit || "" }} · {{ item.category }}</text>
          </view>
          <text class="row-days" :class="daysClass(item.days_left)">{{ daysText(item.days_left) }}</text>
        </view>
      </view>
    </view>

    <view v-if="expiring.length" class="tip card">
      <text class="tip-title">优先处理</text>
      <text class="tip-text">
        {{ expiring.slice(0, 4).map((item) => item.ingredient_name).join("、") }}
        快到期了，打开广场看看能做什么。
      </text>
    </view>
  </view>
</template>

<style scoped>
.summary {
  display: flex;
  align-items: center;
  padding: 24rpx 20rpx;
  gap: 8rpx;
}

.summary-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4rpx;
}

.summary-num {
  font-size: 36rpx;
  font-weight: 700;
}

.summary-num.warn { color: #c0802f; }
.summary-num.danger { color: #b23b32; }

.summary-label {
  color: #8a8378;
  font-size: 21rpx;
}

.summary-add {
  flex-shrink: 0;
  background: #24211e;
  color: #fff;
  border-radius: 999rpx;
  padding: 16rpx 24rpx;
  font-size: 23rpx;
}

.search {
  display: flex;
  align-items: center;
  gap: 10rpx;
  margin-top: 20rpx;
  padding: 18rpx 22rpx;
}

.search-icon {
  color: #a79c8d;
  font-size: 30rpx;
}

.search-input {
  flex: 1;
  font-size: 26rpx;
}

.search-placeholder {
  color: #b3a99b;
}

.chips {
  margin: 18rpx -28rpx 4rpx;
  white-space: nowrap;
}

.chips-inner {
  display: inline-flex;
  gap: 12rpx;
  padding: 4rpx 28rpx 10rpx;
}

.chip {
  padding: 10rpx 22rpx;
  border-radius: 999rpx;
  background: #fffdf9;
  border: 1rpx solid #e7dfd4;
  color: #6f6659;
  font-size: 23rpx;
}

.chip.active {
  background: #24211e;
  border-color: #24211e;
  color: #fff;
}

.location-manage {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4rpx 6rpx 0;
  font-size: 23rpx;
  color: #6f6659;
}

.link {
  color: #e36a35;
  font-size: 23rpx;
}

.group {
  margin-top: 26rpx;
}

.group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 0 6rpx 12rpx;
}

.group-name {
  font-size: 27rpx;
  font-weight: 600;
}

.group-count {
  color: #a29787;
  font-size: 21rpx;
}

.list {
  overflow: hidden;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 22rpx 24rpx;
  border-bottom: 1rpx solid #f1ebe1;
}

.row:last-child {
  border-bottom: none;
}

.row-main {
  display: flex;
  flex-direction: column;
  gap: 4rpx;
}

.row-name {
  font-size: 28rpx;
  font-weight: 600;
}

.row-meta {
  color: #8a8378;
  font-size: 22rpx;
}

.row-days {
  font-size: 21rpx;
  padding: 6rpx 12rpx;
  border-radius: 999rpx;
  background: #f3eee6;
  white-space: nowrap;
}

.days-danger { color: #b23b32; background: #f8e1dd; }
.days-warn { color: #a86224; background: #f9e8d2; }
.days-soon { color: #8a6a20; background: #f7efcf; }
.days-safe { color: #5f7f58; background: #e8f0e3; }

.retry {
  margin: 24rpx auto 0;
  width: 250rpx;
}

.tip {
  margin-top: 26rpx;
  padding: 24rpx;
}

.tip-title {
  display: block;
  font-size: 26rpx;
  font-weight: 600;
}

.tip-text {
  display: block;
  margin-top: 8rpx;
  color: #8a8378;
  font-size: 23rpx;
  line-height: 1.5;
}
</style>
