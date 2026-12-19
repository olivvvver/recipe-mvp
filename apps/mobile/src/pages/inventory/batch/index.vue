<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { ensureLogin } from "../../../api/auth";
import { api } from "../../../api/client";
import type {
  Ingredient,
  IngredientTemplates,
  Location,
  PackageTemplate,
} from "../../../api/types";
import { daysClass, daysText } from "../../../utils/presentation";

const mode = ref<"new" | "edit">("new");
const batchId = ref("");
const loading = ref(false);
const loaded = ref(false);
const saving = ref(false);
const error = ref("");

// 食材搜索与选择
const searchKeyword = ref("");
const searchResults = ref<Ingredient[]>([]);
const searchLoading = ref(false);
let pendingSearch = "";
const selectedIngredient = ref<Ingredient | null>(null);
const templates = ref<IngredientTemplates | null>(null);

// 位置和库存表单
const locations = ref<Location[]>([]);
const form = reactive({
  quantity: "1",
  unit: "",
  location_id: "",
  purchase_date: "",
  production_date: "",
  shelf_life_days: "",
  expiry_date: "",
  expiry_manual: false,
  note: "",
});

// 编辑模式附加状态
const batchStatus = ref("active");
const batchDaysLeft = ref<number | null>(null);
const openedAt = ref("");
const afterOpeningDays = ref("");
const ingredientName = ref("");

const packages = computed<PackageTemplate[]>(() => templates.value?.packages || []);
const visibleLocations = computed(() =>
  locations.value.filter((loc) => loc.name !== "未指定"),
);
const selectedLocation = computed(() =>
  locations.value.find((loc) => loc.id === form.location_id),
);

/** 生成 YYYY-MM-DD。 */
function dateStr(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function todayStr(): string {
  return dateStr(new Date());
}

/** 在日期字符串上加天数。 */
function addDays(base: string, days: number): string {
  const date = new Date(`${base}T00:00:00`);
  date.setDate(date.getDate() + days);
  return dateStr(date);
}

/** 根据食材模板、位置类型和开封状态找默认保质期天数。 */
function shelfDaysFor(
  tpl: IngredientTemplates | null,
  locationType: string,
  openedState: "unopened" | "opened" = "unopened",
): number | null {
  if (!tpl) return null;
  const exact = tpl.shelf_life.find(
    (item) =>
      item.storage_type === locationType && item.opened_state === openedState,
  );
  if (exact) return exact.days;
  if (openedState === "opened") {
    const anyOpened = tpl.shelf_life.find((item) => item.opened_state === "opened");
    return anyOpened ? anyOpened.days : null;
  }
  return null;
}

/** 根据当前表单重算到期日（非手动模式下）。 */
function recomputeExpiry() {
  if (form.expiry_manual) return;
  const days = Number(form.shelf_life_days);
  const base = form.production_date || form.purchase_date;
  if (base && Number.isFinite(days) && form.shelf_life_days !== "") {
    form.expiry_date = addDays(base, days);
  } else {
    form.expiry_date = "";
  }
}

/** 选中食材后加载模板、默认位置、默认包装和保质期。 */
async function selectIngredient(ingredient: Ingredient) {
  selectedIngredient.value = ingredient;
  ingredientName.value = ingredient.name;
  searchResults.value = [];
  searchKeyword.value = ingredient.name;
  try {
    templates.value = await api.ingredientTemplates(ingredient.id);
  } catch (e) {
    templates.value = null;
    error.value = e instanceof Error ? e.message : "模板加载失败";
  }

  const defaultPackage =
    templates.value?.packages.find((item) => item.is_default) ||
    templates.value?.packages[0];
  if (defaultPackage) {
    form.quantity = String(defaultPackage.quantity);
    form.unit = defaultPackage.unit;
  } else {
    form.quantity = "1";
    form.unit = ingredient.default_unit || "";
  }

  if (!form.location_id) {
    const firstStorage = templates.value?.shelf_life[0]?.storage_type;
    const preferred = visibleLocations.value.find((loc) => loc.type === firstStorage);
    form.location_id = preferred?.id || visibleLocations.value[0]?.id || "";
  }
  applyLocationShelfLife();
}

/** 选中位置后按位置类型带出保质期模板。 */
function applyLocationShelfLife() {
  const loc = selectedLocation.value;
  if (!loc) return;
  const days = shelfDaysFor(templates.value, loc.type, "unopened");
  if (days !== null) {
    form.shelf_life_days = String(days);
    form.expiry_manual = false;
    recomputeExpiry();
  }
}

function onLocationTap(loc: Location) {
  form.location_id = loc.id;
  applyLocationShelfLife();
}

/** 搜索食材（空关键词时展示常见食材）。 */
async function searchIngredients(keyword: string) {
  searchLoading.value = true;
  error.value = "";
  try {
    searchResults.value = await api.ingredients(keyword.trim());
  } catch (e) {
    error.value = e instanceof Error ? e.message : "搜索失败";
  } finally {
    searchLoading.value = false;
  }
}

function eventValue(e: any): string {
  return String(e?.detail?.value ?? e?.target?.value ?? "");
}

function onSearchInput(e: any) {
  pendingSearch = eventValue(e);
  searchKeyword.value = pendingSearch;
}

function onSearchBlur(e: any) {
  pendingSearch = eventValue(e);
  searchKeyword.value = pendingSearch;
}

function onSearchConfirm(e: any) {
  pendingSearch = eventValue(e);
  searchKeyword.value = pendingSearch;
  searchIngredients(pendingSearch);
}

/** 点击搜索按钮时用当前输入内容搜索。 */
function runSearch() {
  searchIngredients(pendingSearch || searchKeyword.value);
}

/** 重新选择食材，清空当前选择并展示常见食材。 */
async function changeIngredient() {
  selectedIngredient.value = null;
  templates.value = null;
  searchResults.value = [];
  searchKeyword.value = "";
  pendingSearch = "";
  await searchIngredients("");
}

/** 搜不到时创建家庭私有食材（公共重名会直接返回公共食材）。 */
async function createPrivate() {
  const name = (pendingSearch || searchKeyword.value || "").trim();
  if (!name) {
    uni.showToast({ title: "先输入食材名", icon: "none" });
    return;
  }
  try {
    const ingredient = await api.createPrivateIngredient({
      name,
      category: "其他",
      default_unit: "个",
    });
    await selectIngredient(ingredient);
    if (!ingredient.is_public) {
      uni.showToast({ title: "已创建家庭私有食材", icon: "none" });
    }
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "创建失败", icon: "none" });
  }
}

function onQuantityBlur(e: { detail: { value: string } }) {
  form.quantity = e.detail.value;
}
function onUnitBlur(e: { detail: { value: string } }) {
  form.unit = e.detail.value;
}
function onShelfDaysBlur(e: { detail: { value: string } }) {
  form.shelf_life_days = e.detail.value;
  form.expiry_manual = false;
  recomputeExpiry();
}
function onPurchaseDate(e: { detail: { value: string } }) {
  form.purchase_date = e.detail.value;
  recomputeExpiry();
}
function onProductionDate(e: { detail: { value: string } }) {
  form.production_date = e.detail.value;
  recomputeExpiry();
}
function clearProductionDate() {
  form.production_date = "";
  recomputeExpiry();
}
function onExpiryDate(e: { detail: { value: string } }) {
  form.expiry_date = e.detail.value;
  form.expiry_manual = true;
}
function clearExpiry() {
  form.expiry_date = "";
  form.shelf_life_days = "";
  form.expiry_manual = false;
}
function onNoteBlur(e: { detail: { value: string } }) {
  form.note = e.detail.value;
}
function onOpenedAt(e: { detail: { value: string } }) {
  openedAt.value = e.detail.value;
}
function onAfterOpeningBlur(e: { detail: { value: string } }) {
  afterOpeningDays.value = e.detail.value;
}

/** 提交新增批次。 */
async function submitNew() {
  if (!selectedIngredient.value) {
    uni.showToast({ title: "先选择食材", icon: "none" });
    return;
  }
  const quantity = Number(form.quantity);
  if (!Number.isFinite(quantity) || quantity <= 0) {
    uni.showToast({ title: "数量要大于 0", icon: "none" });
    return;
  }
  if (!form.location_id) {
    uni.showToast({ title: "先选择存放位置", icon: "none" });
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await api.createBatch({
      ingredient_id: selectedIngredient.value.id,
      location_id: form.location_id,
      quantity,
      unit: form.unit || selectedIngredient.value.default_unit || null,
      purchase_date: form.purchase_date || null,
      production_date: form.production_date || null,
      shelf_life_days: form.shelf_life_days === "" ? null : Number(form.shelf_life_days),
      expiry_date: form.expiry_manual ? form.expiry_date || null : null,
      note: form.note || null,
    });
    uni.showToast({ title: "已入库", icon: "none" });
    setTimeout(() => uni.navigateBack(), 500);
  } catch (e) {
    error.value = e instanceof Error ? e.message : "保存失败";
  } finally {
    saving.value = false;
  }
}

/** 编辑模式：加载批次与位置。 */
async function loadBatch() {
  loading.value = true;
  error.value = "";
  try {
    const [batch, locs] = await Promise.all([
      api.batch(batchId.value),
      api.locations(),
    ]);
    locations.value = locs;
    ingredientName.value = batch.ingredient_name;
    batchStatus.value = batch.status;
    batchDaysLeft.value = batch.days_left;
    form.quantity = String(batch.quantity);
    form.unit = batch.unit || "";
    form.location_id = batch.location_id || "";
    form.purchase_date = batch.purchase_date || "";
    form.production_date = batch.production_date || "";
    form.shelf_life_days =
      batch.shelf_life_days !== null && batch.shelf_life_days !== undefined
        ? String(batch.shelf_life_days)
        : "";
    form.expiry_date = batch.expiry_date || "";
    form.expiry_manual = true;
    form.note = batch.note || "";
    openedAt.value = todayStr();
    const loc = locs.find((item) => item.id === batch.location_id);
    try {
      const tpl = await api.ingredientTemplates(batch.ingredient_id);
      const days = shelfDaysFor(tpl, loc?.type || "other", "opened");
      afterOpeningDays.value = days !== null ? String(days) : "";
    } catch {
      afterOpeningDays.value = "";
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : "加载失败";
  } finally {
    loading.value = false;
    loaded.value = true;
  }
}

/** 保存编辑：数量、单位、位置、到期日、备注。 */
async function saveEdit() {
  const quantity = Number(form.quantity);
  if (!Number.isFinite(quantity) || quantity < 0) {
    uni.showToast({ title: "数量不正确", icon: "none" });
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await api.updateBatch(batchId.value, {
      quantity,
      unit: form.unit || null,
      location_id: form.location_id || null,
      expiry_date: form.expiry_date || undefined,
      note: form.note || null,
    });
    uni.showToast({ title: "已保存", icon: "none" });
    setTimeout(() => uni.navigateBack(), 500);
  } catch (e) {
    error.value = e instanceof Error ? e.message : "保存失败";
  } finally {
    saving.value = false;
  }
}

/** 开封当前批次。 */
async function openCurrent() {
  try {
    await api.openBatch(batchId.value, {
      opened_at: openedAt.value || todayStr(),
      after_opening_days: afterOpeningDays.value === ""
        ? undefined
        : Number(afterOpeningDays.value),
    });
    uni.showToast({ title: "已记录开封", icon: "none" });
    loadBatch();
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "开封失败", icon: "none" });
  }
}

/** 用完/报废。 */
async function closeCurrent(action: "finish" | "discard") {
  const label = action === "finish" ? "用完" : "报废";
  const res = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: `确认${label}？`,
      content: action === "finish" ? "数量会归零，批次标记为已用完。" : "数量会归零，批次标记为已报废。",
      success: (result) => resolve(Boolean(result.confirm)),
      fail: () => resolve(false),
    });
  });
  if (!res) return;
  try {
    if (action === "finish") await api.finishBatch(batchId.value);
    else await api.discardBatch(batchId.value);
    uni.showToast({ title: `已${label}`, icon: "none" });
    setTimeout(() => uni.navigateBack(), 500);
  } catch (e) {
    uni.showToast({ title: e instanceof Error ? e.message : "操作失败", icon: "none" });
  }
}

onLoad(async (options) => {
  if (!(await ensureLogin())) {
    uni.navigateTo({ url: "/pages/auth/login/index" });
    return;
  }
  try {
    locations.value = await api.locations();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "位置加载失败";
  }
  const id = options?.id ? String(options.id) : "";
  if (id) {
    mode.value = "edit";
    batchId.value = id;
    await loadBatch();
  } else {
    mode.value = "new";
    form.purchase_date = todayStr();
    const preferred = visibleLocations.value.find((loc) => loc.type === "fridge");
    form.location_id = preferred?.id || visibleLocations.value[0]?.id || "";
    await searchIngredients("");
  }
});
</script>

<template>
  <view class="page batch-page">
    <view class="hero">
      <text class="hero-title">{{ mode === "new" ? "添加食材" : "编辑批次" }}</text>
      <text class="hero-sub">{{ mode === "new" ? "选食材、填数量和位置，保质期自动带出" : ingredientName }}</text>
    </view>

    <view v-if="loading" class="empty"><text>正在加载…</text></view>
    <view v-else-if="error && mode === 'edit' && !loaded" class="empty card">
      <text>{{ error }}</text>
    </view>

    <template v-else>
      <!-- 新增：选择食材 -->
      <view v-if="mode === 'new'" class="panel card">
        <text class="field-title">1. 选择食材</text>
        <view v-if="selectedIngredient" class="selected-chip">
          <text class="selected-name">{{ selectedIngredient.name }}</text>
          <text class="selected-meta">{{ selectedIngredient.category }} · {{ selectedIngredient.default_unit || "无默认单位" }}</text>
          <text class="change" @tap="changeIngredient">更换</text>
        </view>
        <template v-else>
          <view class="search-row">
            <input
              class="search-input"
              placeholder="搜食材，如 番茄、鸡蛋"
              confirm-type="search"
              @input="onSearchInput"
              @blur="onSearchBlur"
              @confirm="onSearchConfirm"
            />
            <view class="search-btn" @tap="runSearch">搜索</view>
          </view>
          <view v-if="searchLoading" class="muted small">搜索中…</view>
          <view v-else-if="searchResults.length" class="result-list">
            <view
              v-for="item in searchResults"
              :key="item.id"
              class="result-row"
              @tap="selectIngredient(item)"
            >
              <text>{{ item.name }}</text>
              <text class="muted small">{{ item.category }}{{ item.is_public ? "" : " · 私有" }}</text>
            </view>
          </view>
          <view v-else class="empty-inline">
            <text class="muted">没有找到这个食材</text>
            <view class="btn-ghost small-btn" @tap="createPrivate">创建家庭私有食材</view>
          </view>
        </template>
      </view>

      <!-- 表单 -->
      <template v-if="mode === 'edit' || selectedIngredient">
        <view class="panel card">
          <text class="field-title">2. 数量与位置</text>

          <view v-if="mode === 'new' && packages.length" class="form-block">
            <text class="label">数量模板</text>
            <view class="chips">
              <view
                v-for="pkg in packages"
                :key="pkg.label"
                class="chip"
                :class="{ active: form.quantity === String(pkg.quantity) && form.unit === pkg.unit }"
                @tap="form.quantity = String(pkg.quantity); form.unit = pkg.unit"
              >{{ pkg.label }}</view>
            </view>
          </view>

          <view class="form-grid">
            <view class="form-block">
              <text class="label">数量</text>
              <input
                class="text-input"
                type="digit"
                :value="form.quantity"
                @blur="onQuantityBlur"
              />
            </view>
            <view class="form-block">
              <text class="label">单位</text>
              <input
                class="text-input"
                type="text"
                :value="form.unit"
                placeholder="个 / g / 盒"
                @blur="onUnitBlur"
              />
            </view>
          </view>

          <view class="form-block">
            <text class="label">存放位置</text>
            <view class="chips">
              <view
                v-for="loc in visibleLocations"
                :key="loc.id"
                class="chip"
                :class="{ active: form.location_id === loc.id }"
                @tap="onLocationTap(loc)"
              >{{ loc.name }}</view>
            </view>
          </view>
        </view>

        <view class="panel card">
          <text class="field-title">3. 日期与保质期</text>
          <view class="form-grid">
            <view class="form-block">
              <text class="label">购买日期</text>
              <picker mode="date" :value="form.purchase_date || todayStr()" @change="onPurchaseDate">
                <view class="picker-value">{{ form.purchase_date || "选择日期" }}</view>
              </picker>
            </view>
            <view class="form-block">
              <text class="label">生产日期（可选）</text>
              <picker mode="date" :value="form.production_date || todayStr()" @change="onProductionDate">
                <view class="picker-value">{{ form.production_date || "未填写" }}</view>
              </picker>
              <text v-if="form.production_date" class="clear-link" @tap="clearProductionDate">清空</text>
            </view>
          </view>

          <view class="form-grid">
            <view class="form-block">
              <text class="label">保质期天数</text>
              <input
                class="text-input"
                type="number"
                :value="form.shelf_life_days"
                placeholder="如 7"
                @blur="onShelfDaysBlur"
              />
            </view>
            <view class="form-block">
              <text class="label">到期日</text>
              <picker mode="date" :value="form.expiry_date || todayStr()" @change="onExpiryDate">
                <view class="picker-value">{{ form.expiry_date || "无到期日" }}</view>
              </picker>
              <text v-if="form.expiry_date" class="clear-link" @tap="clearExpiry">设为无到期日</text>
            </view>
          </view>
          <text class="hint">默认按购买日期 + 模板天数计算；填了生产日期则按生产日期；到期日可手动改。</text>

          <view class="form-block">
            <text class="label">备注</text>
            <input
              class="text-input"
              type="text"
              :value="form.note"
              placeholder="可选"
              @blur="onNoteBlur"
            />
          </view>
        </view>

        <view v-if="mode === 'edit'" class="panel card">
          <view class="status-row">
            <text class="field-title">当前状态</text>
            <text class="status-badge" :class="daysClass(batchDaysLeft)">
              {{ batchStatus === "active" ? daysText(batchDaysLeft) : batchStatus === "finished" ? "已用完" : "已报废" }}
            </text>
          </view>

          <template v-if="batchStatus === 'active'">
            <view class="open-box">
              <text class="label">开封记录</text>
              <view class="form-grid">
                <view class="form-block">
                  <text class="label small">开封日期</text>
                  <picker mode="date" :value="openedAt || todayStr()" @change="onOpenedAt">
                    <view class="picker-value">{{ openedAt || todayStr() }}</view>
                  </picker>
                </view>
                <view class="form-block">
                  <text class="label small">开封后可保存天数</text>
                  <input
                    class="text-input"
                    type="number"
                    :value="afterOpeningDays"
                    placeholder="模板自动或手填"
                    @blur="onAfterOpeningBlur"
                  />
                </view>
              </view>
              <view class="btn-ghost" @tap="openCurrent">记录开封</view>
            </view>

            <view class="action-row">
              <view class="btn-ghost action-btn" @tap="closeCurrent('finish')">用完了</view>
              <view class="btn-ghost danger-btn action-btn" @tap="closeCurrent('discard')">报废</view>
            </view>
          </template>
        </view>

        <text v-if="error" class="error">{{ error }}</text>

        <view v-if="mode === 'new'" class="btn-primary submit" @tap="submitNew">
          {{ saving ? "保存中…" : "确认入库" }}
        </view>
        <view v-else-if="batchStatus === 'active'" class="btn-primary submit" @tap="saveEdit">
          {{ saving ? "保存中…" : "保存修改" }}
        </view>
      </template>

      <view v-if="mode === 'edit' && batchStatus !== 'active'" class="empty card">
        <text>这个批次已经{{ batchStatus === "finished" ? "用完" : "报废" }}，不能再操作。</text>
      </view>
    </template>
  </view>
</template>

<style scoped>
.batch-page {
  padding-bottom: 120rpx;
}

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

.selected-chip {
  display: flex;
  align-items: center;
  gap: 12rpx;
  background: #f3eee6;
  border-radius: 16rpx;
  padding: 18rpx 20rpx;
}

.selected-name {
  font-size: 30rpx;
  font-weight: 600;
}

.selected-meta {
  flex: 1;
  color: #8a8378;
  font-size: 22rpx;
}

.change {
  color: #e36a35;
  font-size: 24rpx;
}

.search-row {
  display: flex;
  gap: 10rpx;
  align-items: center;
}

.search-input {
  flex: 1;
  background: #fff;
  border: 1rpx solid #e7dfd4;
  border-radius: 14rpx;
  padding: 18rpx 20rpx;
  font-size: 26rpx;
}

.search-btn {
  background: #24211e;
  color: #fff;
  border-radius: 14rpx;
  padding: 18rpx 24rpx;
  font-size: 24rpx;
}

.result-list {
  margin-top: 14rpx;
  max-height: 360rpx;
  overflow-y: auto;
}

.result-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18rpx 8rpx;
  border-bottom: 1rpx solid #f1ebe1;
  font-size: 26rpx;
}

.result-row:last-child {
  border-bottom: none;
}

.small {
  font-size: 21rpx;
}

.empty-inline {
  text-align: center;
  padding: 26rpx 0 8rpx;
}

.small-btn {
  display: inline-flex;
  margin-top: 14rpx;
  padding: 14rpx 24rpx;
}

.form-grid {
  display: flex;
  gap: 16rpx;
}

.form-grid > .form-block {
  flex: 1;
  min-width: 0;
}

.form-block {
  margin-bottom: 18rpx;
}

.label {
  display: block;
  color: #6f6659;
  font-size: 23rpx;
  margin-bottom: 8rpx;
}

.label.small {
  font-size: 21rpx;
}

.text-input,
.picker-value {
  width: 100%;
  background: #fff;
  border: 1rpx solid #e7dfd4;
  border-radius: 12rpx;
  padding: 16rpx 18rpx;
  font-size: 26rpx;
  min-height: 76rpx;
  display: flex;
  align-items: center;
  box-sizing: border-box;
}

.picker-value {
  color: #24211e;
}

.clear-link {
  display: inline-block;
  color: #e36a35;
  font-size: 21rpx;
  margin-top: 6rpx;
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

.hint {
  display: block;
  color: #a29787;
  font-size: 21rpx;
  line-height: 1.5;
  margin: -6rpx 0 16rpx;
}

.status-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16rpx;
}

.status-row .field-title {
  margin-bottom: 0;
}

.status-badge {
  font-size: 22rpx;
  padding: 6rpx 14rpx;
  border-radius: 999rpx;
  background: #f3eee6;
}

.days-danger { color: #b23b32; background: #f8e1dd; }
.days-warn { color: #a86224; background: #f9e8d2; }
.days-soon { color: #8a6a20; background: #f7efcf; }
.days-safe { color: #5f7f58; background: #e8f0e3; }

.open-box {
  background: #faf7f1;
  border-radius: 14rpx;
  padding: 18rpx;
  margin-bottom: 18rpx;
}

.action-row {
  display: flex;
  gap: 14rpx;
}

.action-btn {
  flex: 1;
}

.danger-btn {
  color: #b23b32;
  border-color: #f0c3bf;
}

.error {
  display: block;
  color: #b23b32;
  font-size: 23rpx;
  margin: 8rpx 0 12rpx;
}

.submit {
  margin-top: 8rpx;
}
</style>
