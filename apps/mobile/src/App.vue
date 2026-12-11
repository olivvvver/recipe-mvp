<script setup lang="ts">
import { onLaunch } from "@dcloudio/uni-app";
import { ensureLogin } from "./api/auth";

// 启动时恢复登录态；小程序会尝试静默 wx.login，H5 没有 token 时保持未登录。
onLaunch(async () => {
  await ensureLogin();
  console.log("食橱有方 launched");
});
</script>

<style>
/* 全局基础样式：暖色背景、统一字体和卡片/按钮风格。 */
page,
body {
  background: #f6f3ee;
  color: #24211e;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 28rpx;
  line-height: 1.5;
}

view,
text,
scroll-view,
input,
button {
  box-sizing: border-box;
}

.page {
  min-height: 100vh;
  padding: 28rpx 28rpx 60rpx;
  max-width: 1120px;
  margin: 0 auto;
}

.hero {
  padding: 12rpx 4rpx 28rpx;
}

.hero-title {
  display: block;
  font-size: 46rpx;
  font-weight: 700;
  letter-spacing: 1rpx;
}

.hero-sub {
  display: block;
  margin-top: 10rpx;
  color: #8a8378;
  font-size: 25rpx;
}

.section-title {
  display: block;
  font-size: 32rpx;
  font-weight: 600;
  margin: 34rpx 4rpx 18rpx;
}

.card {
  background: #fffdf9;
  border: 1rpx solid #ebe5db;
  border-radius: 24rpx;
  box-shadow: 0 6rpx 24rpx rgba(88, 70, 48, 0.05);
}

.muted {
  color: #8a8378;
}

.empty {
  padding: 70rpx 30rpx;
  text-align: center;
  color: #8a8378;
}

.pill {
  display: inline-flex;
  align-items: center;
  padding: 8rpx 18rpx;
  border-radius: 999rpx;
  background: #f1ece3;
  color: #6f6659;
  font-size: 23rpx;
  margin-right: 12rpx;
}

.btn-primary {
  display: flex;
  align-items: center;
  justify-content: center;
  background: #e36a35;
  color: #fff;
  border-radius: 999rpx;
  padding: 22rpx 30rpx;
  font-size: 28rpx;
  font-weight: 600;
}

.btn-ghost {
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fffdf9;
  color: #5b5348;
  border: 1rpx solid #e3dbcf;
  border-radius: 999rpx;
  padding: 20rpx 28rpx;
  font-size: 27rpx;
}

.grid {
  display: flex;
  flex-wrap: wrap;
  margin: 0 -10rpx;
}

.grid > .grid-item {
  width: 50%;
  padding: 0 10rpx 20rpx;
}

@media (min-width: 760px) {
  .grid > .grid-item {
    width: 33.333%;
  }
}

@media (min-width: 1060px) {
  .grid > .grid-item {
    width: 25%;
  }
}
</style>
