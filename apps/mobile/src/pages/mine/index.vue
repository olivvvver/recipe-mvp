<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import RecipeCard from "../../components/RecipeCard.vue";
import { ensureLogin, getStoredUser, logout } from "../../api/auth";
import { api } from "../../api/client";
import type { AppConfig, Household, RecipeCard as RecipeCardType } from "../../api/types";

const user = ref(getStoredUser());

// 「我的」页数据：家庭信息、收藏列表、功能开关。
const household = ref<Household | null>(null);
const favorites = ref<RecipeCardType[]>([]);
const config = ref<AppConfig | null>(null);
const loading = ref(false);
const error = ref("");

/** 并行加载家庭、收藏和配置。 */
async function load() {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const [home, favs, cfg] = await Promise.all([
      api.household(),
      api.favorites(),
      api.config(),
    ]);
    household.value = home;
    favorites.value = favs;
    config.value = cfg;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

// 进入「我的」先确保登录；未登录跳登录页。
onShow(async () => {
  if (!(await ensureLogin())) {
    uni.navigateTo({ url: "/pages/auth/login/index" });
    return;
  }
  user.value = getStoredUser();
  load();
});

/** 退出登录并回到首页。 */
async function doLogout() {
  await logout();
  uni.switchTab({ url: "/pages/index/index" });
}

/** 复制家庭邀请码到剪贴板。 */
function copyInvite() {
  if (!household.value) return;
  uni.setClipboardData({
    data: household.value.invite_code,
    success: () => uni.showToast({ title: "邀请码已复制", icon: "none" }),
  });
}

/** 打开收藏的菜谱详情。 */
function openRecipe(id: string) {
  uni.navigateTo({ url: `/pages/recipe/detail?id=${id}` });
}

/** 切换到菜单广场。 */
function goPlaza() {
  uni.switchTab({ url: "/pages/plaza/index" });
}
</script>

<template>
  <view class="page">
    <view class="profile card">
      <view class="avatar">🍳</view>
      <view class="profile-main">
        <view class="profile-name-row">
          <text class="profile-name">{{ user?.nickname || "用户" }}</text>
          <text class="demo-badge">已登录</text>
        </view>
        <text class="profile-sub">{{ user?.email || "微信账号" }} · {{ household?.name || "我的家" }} · {{ household?.member_count || 1 }} 位成员</text>
      </view>
    </view>

    <view v-if="error" class="empty card">
      <text>{{ error }}</text>
      <view class="btn-ghost retry" @tap="load">重新加载</view>
    </view>

    <view class="stats card">
      <view class="stat">
        <text class="stat-num">{{ household?.locations.length || 0 }}</text>
        <text class="stat-label">存放位置</text>
      </view>
      <view class="stat">
        <text class="stat-num">{{ favorites.length }}</text>
        <text class="stat-label">收藏菜单</text>
      </view>
      <view class="stat">
        <text class="stat-num">{{ config?.recipe_count || 0 }}</text>
        <text class="stat-label">官方菜单</text>
      </view>
    </view>

    <view class="invite card" @tap="copyInvite">
      <view>
        <text class="invite-label">家庭邀请码</text>
        <text class="invite-code">{{ household?.invite_code || "DEMO01" }}</text>
      </view>
      <text class="invite-action">复制</text>
    </view>

    <view class="section-head">
      <text class="section-title">我的收藏</text>
      <text class="link" @tap="goPlaza">去广场 ›</text>
    </view>

    <view v-if="favorites.length" class="grid">
      <view v-for="recipe in favorites" :key="recipe.id" class="grid-item">
        <RecipeCard :recipe="recipe" favorited @open="openRecipe" />
      </view>
    </view>
    <view v-else class="empty card">
      <text>还没有收藏，去广场挑几道喜欢的</text>
    </view>

    <view class="about card">
      <text class="about-title">关于「食橱有方」</text>
      <text class="about-text">
        骨架版 0.1.0。菜单数据来自 HowToCook（Unlicense，公有领域）。
        库存、推荐、收藏、登录接口已打通；入库表单、做菜扣库存、投稿审核将在后续版本补齐。
      </text>
    </view>

    <view class="btn-ghost logout-btn" @tap="doLogout">退出登录</view>
  </view>
</template>

<style scoped>
.profile {
  display: flex;
  align-items: center;
  gap: 20rpx;
  padding: 28rpx;
}

.avatar {
  width: 100rpx;
  height: 100rpx;
  border-radius: 30rpx;
  background: #f7e8c8;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 50rpx;
}

.profile-main {
  flex: 1;
}

.profile-name-row {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.profile-name {
  font-size: 34rpx;
  font-weight: 700;
}

.demo-badge {
  background: #f3eee6;
  color: #8a7d6b;
  font-size: 19rpx;
  padding: 4rpx 10rpx;
  border-radius: 999rpx;
}

.profile-sub {
  display: block;
  margin-top: 6rpx;
  color: #8a8378;
  font-size: 23rpx;
}

.stats {
  display: flex;
  margin-top: 20rpx;
  padding: 24rpx 0;
}

.stat {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4rpx;
}

.stat-num {
  font-size: 36rpx;
  font-weight: 700;
}

.stat-label {
  color: #8a8378;
  font-size: 21rpx;
}

.invite {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 20rpx;
  padding: 22rpx 26rpx;
}

.invite-label {
  display: block;
  color: #8a8378;
  font-size: 21rpx;
}

.invite-code {
  display: block;
  margin-top: 4rpx;
  font-size: 32rpx;
  font-weight: 700;
  letter-spacing: 4rpx;
}

.invite-action {
  color: #e36a35;
  font-size: 24rpx;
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

.about {
  margin-top: 26rpx;
  padding: 24rpx;
}

.about-title {
  display: block;
  font-size: 25rpx;
  font-weight: 600;
}

.about-text {
  display: block;
  margin-top: 8rpx;
  color: #8a8378;
  font-size: 22rpx;
  line-height: 1.65;
}

.retry {
  margin: 24rpx auto 0;
  width: 250rpx;
}

.logout-btn {
  margin-top: 22rpx;
}
</style>
