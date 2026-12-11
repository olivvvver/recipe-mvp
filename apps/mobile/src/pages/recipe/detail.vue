<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { api } from "../../api/client";
import type { RecipeDetail, RecipeIngredient } from "../../api/types";
import {
  coverEmoji,
  coverKey,
  roleLabel,
} from "../../utils/presentation";

// 详情页数据：菜谱、收藏状态、加载/错误状态和路由参数 ID。
const recipe = ref<RecipeDetail | null>(null);
const favorited = ref(false);
const loading = ref(true);
const error = ref("");
const recipeId = ref("");

// 把食材按「主料/辅料/调料/可选」分组，空分组不展示。
const groups = computed(() => {
  const order = ["main", "secondary", "seasoning", "optional"];
  const labels: Record<string, string> = {
    main: "主料",
    secondary: "辅料",
    seasoning: "调料",
    optional: "可选",
  };
  return order
    .map((role) => ({
      role,
      label: labels[role],
      items: (recipe.value?.ingredients || []).filter((item) => item.role === role),
    }))
    .filter((group) => group.items.length > 0);
});

/** 把用量格式化成「1.5 个」「200g」或「适量」。 */
function amountText(item: RecipeIngredient): string {
  if (item.amount === null || item.amount === undefined) return "适量";
  return `${item.amount}${item.unit || ""}`;
}

/** 加载菜谱详情，并同步当前用户是否已收藏。 */
async function load() {
  if (!recipeId.value) return;
  loading.value = true;
  error.value = "";
  try {
    recipe.value = await api.recipe(recipeId.value);
    uni.setNavigationBarTitle({ title: recipe.value.title });
    try {
      const favorites = await api.favorites();
      favorited.value = favorites.some((item) => item.id === recipeId.value);
    } catch {
      favorited.value = false;
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

// 页面参数里带菜谱 ID，进入后立即加载。
onLoad((options) => {
  recipeId.value = String(options?.id || "");
  load();
});

/** 收藏/取消收藏，并更新按钮和收藏数。 */
async function toggleFavorite() {
  if (!recipe.value) return;
  try {
    const res = favorited.value
      ? await api.unfavorite(recipe.value.id)
      : await api.favorite(recipe.value.id);
    favorited.value = res.favorited;
    recipe.value.favorite_count = res.favorite_count;
    uni.showToast({ title: res.favorited ? "已收藏" : "已取消收藏", icon: "none" });
  } catch (e) {
    const message = e instanceof Error ? e.message : "操作失败";
    if (message.includes("登录")) {
      uni.navigateTo({ url: "/pages/auth/login/index" });
      return;
    }
    uni.showToast({ title: message, icon: "none" });
  }
}

/** 开始做菜：骨架版先提示，后续接入份数选择和扣库存。 */
function startCooking() {
  uni.showToast({
    title: "骨架版：扣库存接口已预留",
    icon: "none",
  });
}

/** 复制菜谱来源链接，方便回到 HowToCook 查看原文。 */
function copySource() {
  if (!recipe.value?.source_url) return;
  uni.setClipboardData({ data: recipe.value.source_url });
}
</script>

<template>
  <view v-if="loading" class="page">
    <view class="empty"><text>正在打开菜谱…</text></view>
  </view>

  <view v-else-if="error" class="page">
    <view class="empty card">
      <text>{{ error }}</text>
      <view class="btn-ghost retry" @tap="load">重新加载</view>
    </view>
  </view>

  <view v-else-if="recipe" class="page detail-page">
    <view class="detail-cover" :class="`cover-${coverKey(recipe.category)}`">
      <text class="cover-emoji">{{ coverEmoji(recipe.category) }}</text>
      <text class="cover-category">{{ recipe.category }} · {{ recipe.cuisine }}</text>
    </view>

    <view class="title-row">
      <text class="detail-title">{{ recipe.title }}</text>
      <view class="fav-btn" :class="{ active: favorited }" @tap="toggleFavorite">
        <text>{{ favorited ? "♥" : "♡" }}</text>
      </view>
    </view>

    <text v-if="recipe.description" class="detail-desc">{{ recipe.description }}</text>

    <view class="meta-row">
      <view class="meta-item"><text class="meta-num">{{ recipe.total_min }}</text><text class="meta-label">分钟</text></view>
      <view class="meta-item"><text class="meta-num">{{ recipe.difficulty }}</text><text class="meta-label">难度</text></view>
      <view class="meta-item"><text class="meta-num">{{ recipe.servings }}</text><text class="meta-label">人份</text></view>
      <view class="meta-item"><text class="meta-num">{{ recipe.calories || "—" }}</text><text class="meta-label">大卡</text></view>
    </view>

    <view class="tags">
      <text v-for="tag in recipe.tags" :key="tag" class="tag">{{ tag }}</text>
    </view>

    <view v-if="recipe.ingredient_tags && recipe.ingredient_tags.length" class="tag-section">
      <text class="tag-label">食材标签</text>
      <view class="tags ingredient-tags">
        <text v-for="tag in recipe.ingredient_tags" :key="tag" class="tag tag-ing">{{ tag }}</text>
      </view>
    </view>

    <view class="action-row">
      <view class="btn-primary action-main" @tap="startCooking">开始做菜</view>
      <view class="btn-ghost action-fav" @tap="toggleFavorite">{{ favorited ? "已收藏" : "收藏" }}</view>
    </view>

    <text class="section-title">食材</text>
    <view v-for="group in groups" :key="group.role" class="ing-group card">
      <view class="ing-group-head">
        <text class="ing-role">{{ group.label }}</text>
        <text class="ing-count">{{ group.items.length }} 样</text>
      </view>
      <view v-for="item in group.items" :key="item.name + item.role" class="ing-row">
        <text class="ing-name" :class="{ staple: item.is_staple }">{{ item.name }}</text>
        <text class="ing-amount">{{ amountText(item) }}</text>
      </view>
    </view>

    <text class="section-title">做法</text>
    <view class="steps card">
      <view v-for="step in recipe.steps" :key="step.step_no" class="step">
        <text class="step-no">{{ step.step_no }}</text>
        <text class="step-content">{{ step.content }}</text>
      </view>
    </view>

    <view class="note card">
      <text class="note-title">关于这道菜</text>
      <text class="note-text">
        来源：{{ recipe.source_author || "官方菜单" }} · 许可：{{ recipe.license || "未标注" }}。
        菜谱仅供烹饪参考，食材新鲜度和火候请以实际情况为准。
      </text>
      <text v-if="recipe.source_url" class="note-link" @tap="copySource">
        复制来源链接
      </text>
    </view>
  </view>
</template>

<style scoped>
.detail-cover {
  height: 270rpx;
  border-radius: 28rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  overflow: hidden;
}

.cover-green { background: linear-gradient(135deg, #e4efdc, #c8ddbb); }
.cover-red { background: linear-gradient(135deg, #f7dfd6, #eec1ad); }
.cover-amber { background: linear-gradient(135deg, #f7e8c8, #ecd3a0); }
.cover-blue { background: linear-gradient(135deg, #dfeaf2, #c2d7e6); }
.cover-yellow { background: linear-gradient(135deg, #f9edc9, #f2d98d); }
.cover-teal { background: linear-gradient(135deg, #d8ece9, #b6d9d4); }
.cover-gray { background: linear-gradient(135deg, #ece8e1, #d8d1c6); }

.cover-emoji {
  font-size: 110rpx;
}

.cover-category {
  position: absolute;
  right: 22rpx;
  bottom: 18rpx;
  color: rgba(36, 33, 30, 0.55);
  font-size: 22rpx;
}

.title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18rpx;
  margin-top: 26rpx;
}

.detail-title {
  font-size: 44rpx;
  font-weight: 700;
  line-height: 1.25;
}

.fav-btn {
  flex-shrink: 0;
  width: 74rpx;
  height: 74rpx;
  border-radius: 50%;
  background: #fffdf9;
  border: 1rpx solid #e7dfd4;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #b0a89c;
  font-size: 38rpx;
}

.fav-btn.active {
  color: #d9534f;
  border-color: #f0c3bf;
  background: #fdf3f2;
}

.detail-desc {
  display: block;
  margin-top: 18rpx;
  color: #6f6659;
  font-size: 26rpx;
  line-height: 1.65;
}

.meta-row {
  display: flex;
  margin-top: 24rpx;
  background: #fffdf9;
  border: 1rpx solid #ebe5db;
  border-radius: 22rpx;
  padding: 20rpx 0;
}

.meta-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2rpx;
}

.meta-num {
  font-size: 30rpx;
  font-weight: 700;
}

.meta-label {
  color: #9a9082;
  font-size: 20rpx;
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  margin-top: 20rpx;
}

.tag {
  background: #f3eee6;
  color: #7a7062;
  font-size: 22rpx;
  padding: 6rpx 14rpx;
  border-radius: 999rpx;
}

.tag-section {
  margin-top: 18rpx;
}

.tag-label {
  display: block;
  color: #8a8378;
  font-size: 21rpx;
  margin-bottom: 8rpx;
}

.ingredient-tags {
  margin-top: 0;
}

.tag-ing {
  background: #eef3ea;
  color: #5f7f58;
}

.action-row {
  display: flex;
  gap: 16rpx;
  margin-top: 26rpx;
}

.action-main {
  flex: 1;
}

.action-fav {
  width: 200rpx;
}

.ing-group {
  margin-bottom: 16rpx;
  overflow: hidden;
}

.ing-group-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 18rpx 24rpx 10rpx;
}

.ing-role {
  font-size: 25rpx;
  font-weight: 700;
  color: #5b5348;
}

.ing-count {
  color: #a29787;
  font-size: 20rpx;
}

.ing-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16rpx 24rpx;
  border-top: 1rpx solid #f3ede4;
}

.ing-name {
  font-size: 26rpx;
}

.ing-name.staple {
  color: #8a8378;
}

.ing-amount {
  color: #6f6659;
  font-size: 23rpx;
}

.steps {
  padding: 8rpx 0;
}

.step {
  display: flex;
  gap: 16rpx;
  padding: 20rpx 24rpx;
  border-bottom: 1rpx solid #f3ede4;
}

.step:last-child {
  border-bottom: none;
}

.step-no {
  flex-shrink: 0;
  width: 42rpx;
  height: 42rpx;
  border-radius: 50%;
  background: #24211e;
  color: #fff;
  font-size: 22rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-top: 2rpx;
}

.step-content {
  flex: 1;
  font-size: 26rpx;
  line-height: 1.65;
}

.note {
  margin-top: 26rpx;
  padding: 24rpx;
}

.note-title {
  display: block;
  font-size: 25rpx;
  font-weight: 600;
}

.note-text {
  display: block;
  margin-top: 8rpx;
  color: #8a8378;
  font-size: 22rpx;
  line-height: 1.6;
}

.note-link {
  display: inline-block;
  margin-top: 14rpx;
  color: #e36a35;
  font-size: 22rpx;
}

.retry {
  margin: 24rpx auto 0;
  width: 250rpx;
}
</style>
