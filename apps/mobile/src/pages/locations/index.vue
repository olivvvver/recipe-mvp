<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { ensureLogin } from "../../api/auth";
import { api } from "../../api/client";
import type { Location } from "../../api/types";

const locations = ref<Location[]>([]);
const loading = ref(false);
const error = ref("");

const newType = ref("other");
const newTypeOptions = [
  { value: "fridge", label: "冷藏" },
  { value: "freezer", label: "冷冻" },
  { value: "pantry", label: "常温" },
  { value: "seasoning", label: "调料" },
  { value: "other", label: "其他" },
];
let pendingNewName = "";
const addKey = ref(0);

const editingId = ref("");
let pendingEditName = "";

const movable = computed(() => locations.value.filter((loc) => !loc.is_system));

const typeLabels: Record<string, string> = {
  fridge: "冷藏",
  freezer: "冷冻",
  pantry: "常温",
  seasoning: "调料",
  other: "其他",
  unspecified: "系统",
};

/** 加载位置列表。 */
async function load() {
  loading.value = true;
  error.value = "";
  try {
    locations.value = await api.locations();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

function eventValue(e: any): string {
  return String(e?.detail?.value ?? e?.target?.value ?? "");
}

function onNewNameInput(e: any) {
  pendingNewName = eventValue(e);
}

function onNewNameBlur(e: any) {
  pendingNewName = eventValue(e);
}

/** 新增位置。 */
async function addLocation() {
  const name = pendingNewName.trim();
  if (!name) {
    uni.showToast({ title: "请输入位置名称", icon: "none" });
    return;
  }
  try {
    await api.createLocation({ name, type: newType.value });
    pendingNewName = "";
    addKey.value += 1;
    uni.showToast({ title: "已添加位置", icon: "none" });
    await load();
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "添加失败", icon: "none" });
  }
}

function startEdit(location: Location) {
  editingId.value = location.id;
  pendingEditName = location.name;
}

function cancelEdit() {
  editingId.value = "";
  pendingEditName = "";
}

function onEditInput(e: any) {
  pendingEditName = eventValue(e);
}

function onEditBlur(e: any) {
  pendingEditName = eventValue(e);
}

/** 保存改名。 */
async function saveEdit(location: Location) {
  const name = (pendingEditName || location.name).trim();
  if (!name) {
    uni.showToast({ title: "名称不能为空", icon: "none" });
    return;
  }
  try {
    await api.updateLocation(location.id, { name });
    editingId.value = "";
    uni.showToast({ title: "已保存", icon: "none" });
    await load();
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "保存失败", icon: "none" });
  }
}

/** 上移/下移：交换排序号后保存两个位置。 */
async function move(location: Location, direction: -1 | 1) {
  const list = movable.value.slice();
  const index = list.findIndex((item) => item.id === location.id);
  const targetIndex = index + direction;
  if (index < 0 || targetIndex < 0 || targetIndex >= list.length) return;
  try {
    await api.updateLocation(location.id, { sort_order: (targetIndex + 1) * 10 });
    await api.updateLocation(list[targetIndex].id, { sort_order: (index + 1) * 10 });
    await load();
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "排序失败", icon: "none" });
  }
}

/** 删除位置；有在库批次时后端会返回 409。 */
async function remove(location: Location) {
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "删除位置？",
      content: `确定删除「${location.name}」吗？位置下还有在库食材时不能删除。`,
      success: (res) => resolve(Boolean(res.confirm)),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;
  try {
    await api.deleteLocation(location.id);
    uni.showToast({ title: "已删除", icon: "none" });
    await load();
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "删除失败", icon: "none" });
  }
}

onLoad(async () => {
  if (!(await ensureLogin())) {
    uni.navigateTo({ url: "/pages/auth/login/index" });
    return;
  }
  await load();
});
</script>

<template>
  <view class="page">
    <view class="hero">
      <text class="hero-title">位置管理</text>
      <text class="hero-sub">冰箱、橱柜、调料架，按你家的习惯来</text>
    </view>

    <view class="panel card">
      <text class="field-title">新增位置</text>
      <view class="add-row">
        <input
          :key="addKey"
          class="text-input"
          placeholder="如：冰箱上层、阳台储物架"
          @input="onNewNameInput"
          @blur="onNewNameBlur"
          @confirm="addLocation"
        />
        <view class="btn-primary add-btn" @tap="addLocation">添加</view>
      </view>
      <view class="chips">
        <view
          v-for="item in newTypeOptions"
          :key="item.value"
          class="chip"
          :class="{ active: newType === item.value }"
          @tap="newType = item.value"
        >{{ item.label }}</view>
      </view>
    </view>

    <view v-if="error" class="empty card">
      <text>{{ error }}</text>
      <view class="btn-ghost retry" @tap="load">重新加载</view>
    </view>
    <view v-else-if="loading && locations.length === 0" class="empty">
      <text>正在加载位置…</text>
    </view>

    <view v-else class="list">
      <view v-for="loc in locations" :key="loc.id" class="row card">
        <view class="row-main">
          <template v-if="editingId === loc.id">
            <input
              class="edit-input"
              :value="loc.name"
              @input="onEditInput"
              @blur="onEditBlur"
              @confirm="saveEdit(loc)"
            />
          </template>
          <template v-else>
            <view class="row-title-line">
              <text class="row-name">{{ loc.name }}</text>
              <text v-if="loc.is_system" class="system-badge">系统</text>
            </view>
            <text class="row-meta">{{ typeLabels[loc.type] || loc.type }} · 排序 {{ loc.sort_order }}</text>
          </template>
        </view>

        <view class="row-actions">
          <template v-if="editingId === loc.id">
            <text class="action primary" @tap="saveEdit(loc)">保存</text>
            <text class="action" @tap="cancelEdit">取消</text>
          </template>
          <template v-else-if="!loc.is_system">
            <text class="action" @tap="move(loc, -1)">上移</text>
            <text class="action" @tap="move(loc, 1)">下移</text>
            <text class="action primary" @tap="startEdit(loc)">改名</text>
            <text class="action danger" @tap="remove(loc)">删除</text>
          </template>
        </view>
      </view>
    </view>

    <text class="tip">「未指定」是系统兜底位置，不能改名或删除；位置下还有在库批次时也不能删除。</text>
  </view>
</template>

<style scoped>
.panel {
  padding: 24rpx 22rpx;
  margin-bottom: 18rpx;
}

.field-title {
  display: block;
  font-size: 28rpx;
  font-weight: 700;
  margin-bottom: 16rpx;
}

.add-row {
  display: flex;
  gap: 12rpx;
  align-items: center;
  margin-bottom: 16rpx;
}

.text-input,
.edit-input {
  flex: 1;
  width: 100%;
  background: #fff;
  border: 1rpx solid #e7dfd4;
  border-radius: 12rpx;
  padding: 16rpx 18rpx;
  font-size: 26rpx;
  box-sizing: border-box;
}

.add-btn {
  flex-shrink: 0;
  padding: 18rpx 26rpx;
  font-size: 25rpx;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
}

.chip {
  padding: 10rpx 20rpx;
  border-radius: 999rpx;
  background: #fff;
  border: 1rpx solid #e7dfd4;
  color: #6f6659;
  font-size: 23rpx;
}

.chip.active {
  background: #24211e;
  border-color: #24211e;
  color: #fff;
}

.list {
  display: flex;
  flex-direction: column;
  gap: 14rpx;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
  padding: 22rpx 22rpx;
}

.row-main {
  flex: 1;
  min-width: 0;
}

.row-title-line {
  display: flex;
  align-items: center;
  gap: 10rpx;
}

.row-name {
  font-size: 28rpx;
  font-weight: 600;
}

.system-badge {
  font-size: 19rpx;
  color: #8a7d6b;
  background: #f3eee6;
  padding: 3rpx 10rpx;
  border-radius: 999rpx;
}

.row-meta {
  display: block;
  margin-top: 6rpx;
  color: #8a8378;
  font-size: 21rpx;
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 14rpx;
  flex-shrink: 0;
}

.action {
  font-size: 22rpx;
  color: #8a8378;
}

.action.primary {
  color: #e36a35;
}

.action.danger {
  color: #b23b32;
}

.retry {
  margin: 24rpx auto 0;
  width: 250rpx;
}

.tip {
  display: block;
  color: #a29787;
  font-size: 21rpx;
  line-height: 1.6;
  margin: 22rpx 6rpx;
}
</style>
