<script setup lang="ts">
import { ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import {
  loginEmail,
  loginWechat,
  registerEmail,
} from "../../../api/auth";

const mode = ref<"login" | "register">("login");
const email = ref("");
const password = ref("");
const nickname = ref("");
const loading = ref(false);
const error = ref("");
const isWeixin = ref(false);

onLoad(() => {
  // #ifdef MP-WEIXIN
  isWeixin.value = true;
  // #endif
});

/** 输入框事件：uni-app 的 input 事件取 detail.value。 */
function onEmailInput(e: { detail: { value: string } }) {
  email.value = e.detail.value;
}

function onPasswordInput(e: { detail: { value: string } }) {
  password.value = e.detail.value;
}

function onNicknameInput(e: { detail: { value: string } }) {
  nickname.value = e.detail.value;
}

/** 登录成功后的跳转：有上一页就返回，否则回首页。 */
function afterLogin() {
  const pages = getCurrentPages();
  if (pages.length > 1) {
    uni.navigateBack();
  } else {
    uni.switchTab({ url: "/pages/index/index" });
  }
}

/** 邮箱登录/注册。 */
async function submitEmail() {
  if (!email.value.trim() || !password.value) {
    error.value = "请填写邮箱和密码";
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    if (mode.value === "login") {
      await loginEmail(email.value.trim(), password.value);
    } else {
      await registerEmail(email.value.trim(), password.value, nickname.value.trim() || undefined);
    }
    afterLogin();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "登录失败";
  } finally {
    loading.value = false;
  }
}

/** 微信小程序静默登录。 */
async function submitWechat() {
  loading.value = true;
  error.value = "";
  try {
    await loginWechat();
    afterLogin();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "微信登录失败";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <view class="page auth-page">
    <view class="auth-hero">
      <view class="auth-logo">🍳</view>
      <text class="auth-title">{{ mode === "login" ? "欢迎回来" : "创建你的食橱" }}</text>
      <text class="auth-sub">登录后同步家庭库存、收藏和推荐</text>
    </view>

    <view class="tabs">
      <view class="tab" :class="{ active: mode === 'login' }" @tap="mode = 'login'">登录</view>
      <view class="tab" :class="{ active: mode === 'register' }" @tap="mode = 'register'">注册</view>
    </view>

    <view class="form card">
      <label class="field">
        <text class="label">邮箱</text>
        <input type="text" placeholder="you@example.com" @blur="onEmailInput" @confirm="onEmailInput" />
      </label>
      <label v-if="mode === 'register'" class="field">
        <text class="label">昵称（可选）</text>
        <input type="text" placeholder="怎么称呼你" @blur="onNicknameInput" @confirm="onNicknameInput" />
      </label>
      <label class="field">
        <text class="label">密码</text>
        <input type="password" placeholder="至少 8 位" @blur="onPasswordInput" @confirm="onPasswordInput" />
      </label>

      <text v-if="error" class="error">{{ error }}</text>

      <view class="btn-primary submit" @tap="submitEmail">
        {{ loading ? "请稍候…" : mode === "login" ? "登录" : "注册并登录" }}
      </view>

      <template v-if="isWeixin">
        <view class="divider"><text>或</text></view>
        <view class="btn-ghost wechat" @tap="submitWechat">微信一键登录</view>
      </template>
    </view>

    <text class="auth-tip">开发环境演示账号：demo@example.com / demo123456</text>
  </view>
</template>

<style scoped>
.auth-page {
  padding-top: 60rpx;
}

.auth-hero {
  text-align: center;
  padding: 30rpx 0 40rpx;
}

.auth-logo {
  width: 108rpx;
  height: 108rpx;
  border-radius: 34rpx;
  background: #f7e8c8;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 56rpx;
  margin: 0 auto 20rpx;
}

.auth-title {
  display: block;
  font-size: 42rpx;
  font-weight: 700;
}

.auth-sub {
  display: block;
  margin-top: 8rpx;
  color: #8a8378;
  font-size: 24rpx;
}

.tabs {
  display: flex;
  background: #fffdf9;
  border: 1rpx solid #ebe5db;
  border-radius: 999rpx;
  padding: 8rpx;
  margin-bottom: 20rpx;
}

.tab {
  flex: 1;
  text-align: center;
  padding: 16rpx 0;
  border-radius: 999rpx;
  color: #8a8378;
  font-size: 26rpx;
}

.tab.active {
  background: #24211e;
  color: #fff;
  font-weight: 600;
}

.form {
  padding: 28rpx 26rpx;
}

.field {
  display: block;
  margin-bottom: 20rpx;
}

.label {
  display: block;
  color: #6f6659;
  font-size: 23rpx;
  margin-bottom: 8rpx;
}

.field input {
  width: 100%;
  padding: 20rpx 22rpx;
  border: 1rpx solid #e7dfd4;
  border-radius: 14rpx;
  background: #fff;
  font-size: 27rpx;
}

.error {
  display: block;
  color: #b23b32;
  font-size: 23rpx;
  margin: 4rpx 0 14rpx;
}

.submit {
  margin-top: 10rpx;
}

.divider {
  text-align: center;
  color: #b3a99b;
  font-size: 22rpx;
  padding: 22rpx 0;
}

.wechat {
  width: 100%;
}

.auth-tip {
  display: block;
  text-align: center;
  color: #a29787;
  font-size: 21rpx;
  margin-top: 26rpx;
}
</style>
