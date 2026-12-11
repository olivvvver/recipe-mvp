<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { ensureLogin } from "../../api/auth";
import { api } from "../../api/client";
import type {
  AppConfig,
  InventoryItem,
  Recommendation,
} from "../../api/types";
import { daysClass, daysText } from "../../utils/presentation";

// 首页数据：库存推荐、临期食材、库存总量和功能开关。
const recommendations = ref<Recommendation[]>([]);
const expiring = ref<InventoryItem[]>([]);
const inventory = ref<InventoryItem[]>([]);
const config = ref<AppConfig | null>(null);
const loading = ref(false);
const error = ref("");

// 顶部统计卡片用到的派生数据。
const expiringCount = computed(() => expiring.value.length);
const inventoryCount = computed(() => inventory.value.length);

/** 并行加载首页所需数据；任一接口失败时展示错误和重试按钮。 */
async function load() {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const [recs, exp, inv, cfg] = await Promise.all([
      api.recommendations(6),
      api.expiring(7),
      api.inventory(),
      api.config(),
    ]);
    recommendations.value = recs;
    expiring.value = exp;
    inventory.value = inv;
    config.value = cfg;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

// 每次回到首页都刷新；未登录时交给错误卡片引导登录。
onShow(async () => {
  if (!(await ensureLogin())) {
    error.value = "请先登录后查看库存推荐";
    return;
  }
  load();
});

/** 打开菜谱详情。 */
function openRecipe(id: string) {
  uni.navigateTo({ url: `/pages/recipe/detail?id=${id}` });
}

/** 切换到菜单广场 Tab。 */
function goPlaza() {
  uni.switchTab({ url: "/pages/plaza/index" });
}

/** 切换到库存 Tab。 */
function goInventory() {
  uni.switchTab({ url: "/pages/inventory/index" });
}

/** 去登录页；登录成功后返回首页会自动刷新。 */
function goLogin() {
  uni.navigateTo({ url: "/pages/auth/login/index" });
}
</script>

<template>
  <view class="page">
    <view class="hero home-hero">
      <view>
        <text class="hero-title">今天吃什么</text>
        <text class="hero-sub">看看家里的库存，优先用掉快过期的</text>
      </view>
      <view class="hero-mark">🍳</view>
    </view>

    <view class="stats card">
      <view class="stat">
        <text class="stat-num">{{ inventoryCount }}</text>
        <text class="stat-label">在库食材</text>
      </view>
      <view class="stat-divider" />
      <view class="stat">
        <text class="stat-num warn">{{ expiringCount }}</text>
        <text class="stat-label">临期提醒</text>
      </view>
      <view class="stat-divider" />
      <view class="stat">
        <text class="stat-num">{{ config?.recipe_count ?? 50 }}</text>
        <text class="stat-label">可做菜单</text>
      </view>
    </view>

    <view v-if="error" class="empty card">
      <text>{{ error }}</text>
      <view v-if="error.includes('登录')" class="btn-primary retry" @tap="goLogin">登录 / 注册</view>
      <view v-else class="btn-ghost retry" @tap="load">重新加载</view>
    </view>

    <template v-else>
      <view class="section-head">
        <text class="section-title">临期提醒</text>
        <text class="link" @tap="goInventory">查看库存 ›</text>
      </view>

      <scroll-view v-if="expiring.length" class="expiring-row" scroll-x :show-scrollbar="false">
        <view class="expiring-inner">
          <view v-for="item in expiring" :key="item.id" class="expiring-card card">
            <view class="expiring-top">
              <text class="expiring-name">{{ item.ingredient_name }}</text>
              <text class="expiring-days" :class="daysClass(item.days_left)">{{ daysText(item.days_left) }}</text>
            </view>
            <text class="expiring-meta">{{ item.quantity }}{{ item.unit || "" }} · {{ item.location_name || "未指定" }}</text>
          </view>
        </view>
      </scroll-view>
      <view v-else class="empty card compact">
        <text>没有临期食材，库存很健康</text>
      </view>

      <view class="section-head">
        <text class="section-title">按你的库存推荐</text>
        <text class="link" @tap="goPlaza">去广场逛逛 ›</text>
      </view>

      <view v-if="recommendations.length" class="grid">
        <view v-for="recipe in recommendations" :key="recipe.id" class="grid-item">
          <view class="rec-card card" @tap="openRecipe(recipe.id)">
            <view class="rec-top">
              <text class="rec-title">{{ recipe.title }}</text>
              <text class="rec-score">{{ recipe.matched_main }}/{{ recipe.total_main }}</text>
            </view>
            <text class="rec-meta">{{ recipe.total_min }} 分钟 · {{ recipe.difficulty }} · {{ recipe.category }}</text>
            <view v-if="recipe.expiring_ingredients.length" class="rec-line good">
              优先用：{{ recipe.expiring_ingredients.join("、") }}
            </view>
            <view v-if="recipe.missing_ingredients.length" class="rec-line warn">
              缺：{{ recipe.missing_ingredients.slice(0, 3).join("、") }}
            </view>
            <view v-else class="rec-line good">主料齐了，可以开做</view>
          </view>
        </view>
      </view>

      <view v-else class="empty card">
        <text>先录入几样食材，推荐会更准</text>
        <view class="btn-primary retry" @tap="goInventory">去录入食材</view>
      </view>
    </template>

    <view class="discovery card" @tap="goPlaza">
      <view>
        <text class="discovery-title">还没想好？去菜单广场逛逛</text>
        <text class="discovery-sub">50 道官方菜单，不用库存也能看</text>
      </view>
      <text class="discovery-arrow">›</text>
    </view>
  </view>
</template>

<style scoped>
.home-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.hero-mark {
  width: 86rpx;
  height: 86rpx;
  border-radius: 28rpx;
  background: #f7e8c8;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 44rpx;
}

.stats {
  display: flex;
  align-items: center;
  padding: 26rpx 10rpx;
}

.stat {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6rpx;
}

.stat-num {
  font-size: 40rpx;
  font-weight: 700;
  color: #24211e;
}

.stat-num.warn {
  color: #c65b4e;
}

.stat-label {
  color: #8a8378;
  font-size: 22rpx;
}

.stat-divider {
  width: 1rpx;
  height: 46rpx;
  background: #ece5da;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}

.link {
  color: #e36a35;
  font-size: 23rpx;
}

.expiring-row {
  margin: 0 -28rpx;
  white-space: nowrap;
}

.expiring-inner {
  display: inline-flex;
  gap: 16rpx;
  padding: 2rpx 28rpx 8rpx;
}

.expiring-card {
  width: 300rpx;
  padding: 20rpx;
  display: inline-block;
  white-space: normal;
}

.expiring-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10rpx;
}

.expiring-name {
  font-size: 28rpx;
  font-weight: 600;
}

.expiring-days {
  font-size: 21rpx;
  padding: 4rpx 10rpx;
  border-radius: 999rpx;
  background: #f3eee6;
}

.expiring-meta {
  display: block;
  margin-top: 10rpx;
  color: #8a8378;
  font-size: 22rpx;
}

.days-danger { color: #b23b32; background: #f8e1dd !important; }
.days-warn { color: #a86224; background: #f9e8d2 !important; }
.days-soon { color: #8a6a20; background: #f7efcf !important; }
.days-safe { color: #5f7f58; background: #e8f0e3 !important; }

.rec-card {
  padding: 22rpx;
  min-height: 220rpx;
}

.rec-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12rpx;
}

.rec-title {
  font-size: 29rpx;
  font-weight: 700;
  line-height: 1.35;
}

.rec-score {
  flex-shrink: 0;
  background: #24211e;
  color: #fff;
  border-radius: 999rpx;
  font-size: 20rpx;
  padding: 5rpx 12rpx;
}

.rec-meta {
  display: block;
  margin-top: 10rpx;
  color: #8a8378;
  font-size: 22rpx;
}

.rec-line {
  margin-top: 12rpx;
  font-size: 22rpx;
  line-height: 1.4;
}

.rec-line.good { color: #5f7f58; }
.rec-line.warn { color: #b06b31; }

.compact {
  padding: 36rpx 20rpx;
}

.retry {
  margin: 24rpx auto 0;
  width: 260rpx;
}

.discovery {
  margin-top: 30rpx;
  padding: 26rpx 26rpx;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: linear-gradient(135deg, #24211e, #3a332c);
  border-color: #24211e;
}

.discovery-title {
  display: block;
  color: #fff;
  font-size: 29rpx;
  font-weight: 600;
}

.discovery-sub {
  display: block;
  margin-top: 6rpx;
  color: #cdc3b5;
  font-size: 22rpx;
}

.discovery-arrow {
  color: #f2c28e;
  font-size: 44rpx;
}
</style>
