<script setup lang="ts">
import { computed } from "vue";
import type { RecipeCard } from "../api/types";
import { coverEmoji, coverKey } from "../utils/presentation";

// 卡片入参：菜谱数据 + 当前用户是否已收藏。
const props = defineProps<{
  recipe: RecipeCard;
  favorited?: boolean;
}>();

// 向外抛事件：打开详情、点击收藏。
const emit = defineEmits<{
  (e: "open", id: string): void;
  (e: "favorite", recipe: RecipeCard): void;
}>();

// 优先展示食材标签（番茄/鸡蛋），没有时回退到场景标签。
const displayTags = computed(() => {
  const tags = props.recipe.ingredient_tags?.length
    ? props.recipe.ingredient_tags
    : props.recipe.tags;
  return tags.slice(0, 3);
});
</script>

<template>
  <view class="recipe-card" @tap="emit('open', props.recipe.id)">
    <!-- 封面：没有图片版权素材时用分类渐变 + emoji 占位 -->
    <view class="cover" :class="`cover-${coverKey(props.recipe.category)}`">
      <text class="cover-emoji">{{ coverEmoji(props.recipe.category) }}</text>
      <text v-if="props.recipe.is_featured" class="cover-badge">精选</text>
      <text class="cover-category">{{ props.recipe.category }}</text>
    </view>
    <view class="body">
      <text class="title">{{ props.recipe.title }}</text>
      <text v-if="props.recipe.description" class="desc">{{ props.recipe.description }}</text>
      <view class="meta">
        <text>{{ props.recipe.total_min }} 分钟</text>
        <text class="dot">·</text>
        <text>{{ props.recipe.difficulty }}</text>
        <text v-if="props.recipe.calories" class="dot">·</text>
        <text v-if="props.recipe.calories">{{ props.recipe.calories }} 大卡</text>
      </view>
      <view class="tags">
        <text
          v-for="tag in displayTags"
          :key="tag"
          class="tag tag-ing"
        >{{ tag }}</text>
      </view>
      <!-- 底部：收藏 + 查看做法 -->
      <view class="footer">
        <view class="fav" @tap.stop="emit('favorite', props.recipe)">
          <text :class="{ active: props.favorited }">{{ props.favorited ? "♥" : "♡" }}</text>
          <text class="fav-count">{{ props.recipe.favorite_count }}</text>
        </view>
        <text class="cta">看做法 ›</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.recipe-card {
  background: #fffdf9;
  border: 1rpx solid #ebe5db;
  border-radius: 24rpx;
  overflow: hidden;
  box-shadow: 0 6rpx 24rpx rgba(88, 70, 48, 0.05);
}

.cover {
  position: relative;
  height: 190rpx;
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover-green { background: linear-gradient(135deg, #e4efdc, #c8ddbb); }
.cover-red { background: linear-gradient(135deg, #f7dfd6, #eec1ad); }
.cover-amber { background: linear-gradient(135deg, #f7e8c8, #ecd3a0); }
.cover-blue { background: linear-gradient(135deg, #dfeaf2, #c2d7e6); }
.cover-yellow { background: linear-gradient(135deg, #f9edc9, #f2d98d); }
.cover-teal { background: linear-gradient(135deg, #d8ece9, #b6d9d4); }
.cover-gray { background: linear-gradient(135deg, #ece8e1, #d8d1c6); }

.cover-emoji {
  font-size: 72rpx;
  opacity: 0.9;
}

.cover-badge {
  position: absolute;
  top: 14rpx;
  left: 14rpx;
  background: rgba(36, 33, 30, 0.72);
  color: #fff;
  font-size: 20rpx;
  padding: 5rpx 12rpx;
  border-radius: 999rpx;
}

.cover-category {
  position: absolute;
  right: 14rpx;
  bottom: 12rpx;
  color: rgba(36, 33, 30, 0.55);
  font-size: 22rpx;
}

.body {
  padding: 20rpx 20rpx 18rpx;
}

.title {
  display: block;
  font-size: 30rpx;
  font-weight: 700;
  color: #24211e;
}

.desc {
  display: -webkit-box;
  margin-top: 8rpx;
  color: #8a8378;
  font-size: 22rpx;
  line-height: 1.45;
  overflow: hidden;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.meta {
  display: flex;
  align-items: center;
  gap: 8rpx;
  margin-top: 12rpx;
  color: #6f6659;
  font-size: 22rpx;
}

.dot {
  color: #c9c0b3;
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
  margin-top: 12rpx;
}

.tag {
  background: #f3eee6;
  color: #7a7062;
  font-size: 20rpx;
  padding: 5rpx 12rpx;
  border-radius: 999rpx;
}

.tag-ing {
  background: #eef3ea;
  color: #5f7f58;
}

.footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 16rpx;
}

.fav {
  display: flex;
  align-items: center;
  gap: 6rpx;
  color: #b0a89c;
  font-size: 24rpx;
  padding: 4rpx 0;
}

.fav .active {
  color: #d9534f;
}

.fav-count {
  font-size: 21rpx;
}

.cta {
  color: #e36a35;
  font-size: 23rpx;
  font-weight: 600;
}
</style>
