/**
 * 管理后台前端逻辑。
 *
 * 不依赖框架，直接调用 /api/v1/admin/*：
 * - 登录：校验 X-Admin-Token；
 * - 概览、用户管理、菜谱新增、审核、功能开关。
 */

const state = {
  token: localStorage.getItem("recipe_admin_token") || "",
  tab: "overview",
  stats: null,
};

const $ = (selector) => document.querySelector(selector);

/** 调管理接口；自动带令牌，401 时退回登录页。 */
async function api(path, options = {}) {
  const headers = { "X-Admin-Token": state.token, ...(options.headers || {}) };
  if (options.body) headers["Content-Type"] = "application/json";
  const res = await fetch(`/api/v1/admin${path}`, { ...options, headers });
  if (res.status === 401) {
    logout();
    throw new Error("管理员令牌无效");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `请求失败（${res.status}）`);
  return data;
}

/** 防止用户内容直接插入 HTML 造成 XSS。 */
function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

/** 时间格式化；空值显示 —。 */
function fmtDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("zh-CN", { hour12: false });
}

/** 顶部轻提示。 */
function toast(message, type = "ok") {
  const el = $("#toast");
  el.textContent = message;
  el.className = `toast show ${type === "error" ? "error" : ""}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    el.className = "toast";
  }, 2400);
}

/** 显示登录页。 */
function showLogin() {
  $("#app-view").classList.add("hidden");
  $("#login-view").classList.remove("hidden");
  $("#token-input").focus();
}

/** 显示后台并加载概览。 */
async function showApp() {
  $("#login-view").classList.add("hidden");
  $("#app-view").classList.remove("hidden");
  await loadStats();
}

/** 退出登录：清掉本地令牌。 */
function logout() {
  state.token = "";
  localStorage.removeItem("recipe_admin_token");
  showLogin();
}

/** 用令牌验证登录；成功则保存并进入后台。 */
async function loginWithToken(token) {
  state.token = token;
  try {
    state.stats = await api("/stats");
    localStorage.setItem("recipe_admin_token", token);
    await showApp();
  } catch (error) {
    state.token = "";
    localStorage.removeItem("recipe_admin_token");
    $("#login-error").textContent = error.message || "登录失败";
    showLogin();
  }
}

/** 切换后台标签页，并按需加载数据。 */
function switchTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  document.querySelectorAll(".tab").forEach((section) => {
    section.classList.add("hidden");
  });
  $(`#tab-${tab}`).classList.remove("hidden");
  const titles = {
    overview: "概览",
    users: "用户管理",
    recipes: "菜谱管理",
    reviews: "菜谱审核",
    settings: "功能开关",
  };
  $("#page-title").textContent = titles[tab] || "管理后台";
  if (tab === "overview") loadStats();
  if (tab === "users") loadUsers();
  if (tab === "recipes") loadRecipes();
  if (tab === "reviews") loadReviews();
  if (tab === "settings") loadConfig();
}

/** 加载概览统计。 */
async function loadStats() {
  try {
    state.stats = await api("/stats");
    renderStats(state.stats);
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 渲染概览卡片。 */
function renderStats(stats) {
  const cards = [
    ["用户总数", stats.users],
    ["正常用户", stats.active_users],
    ["已拉黑", stats.banned_users],
    ["菜谱总数", stats.recipes],
    ["待审核", stats.pending_reviews],
    ["收藏总数", stats.favorites],
    ["库存批次", stats.inventory_batches],
    ["家庭数", stats.households],
  ];
  $("#stats-grid").innerHTML = cards
    .map(
      ([label, value]) => `
        <div class="stat-card">
          <div class="label">${escapeHtml(label)}</div>
          <div class="value">${escapeHtml(value)}</div>
        </div>`
    )
    .join("");
}

/** 加载用户列表，支持关键词搜索。 */
async function loadUsers(keyword = "") {
  try {
    const query = keyword ? `?q=${encodeURIComponent(keyword)}` : "";
    const users = await api(`/users${query}`);
    renderUsers(users);
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 渲染用户表格，包含注册时间和最近登录时间。 */
function renderUsers(users) {
  const rows = users
    .map((user) => {
      const banned = user.status === "banned";
      return `
        <tr>
          <td>
            <div class="user-name">${escapeHtml(user.nickname || "未命名")}</div>
            <div class="user-sub">${escapeHtml(user.email || user.phone || "无联系方式")}</div>
          </td>
          <td>${escapeHtml(fmtDate(user.created_at))}</td>
          <td>${escapeHtml(fmtDate(user.last_login_at))}</td>
          <td>${escapeHtml(user.household_count)}</td>
          <td>${escapeHtml(user.favorite_count)}</td>
          <td>
            <span class="badge ${banned ? "red" : "green"}">${banned ? "已拉黑" : "正常"}</span>
          </td>
          <td>
            <div class="actions">
              <button class="${banned ? "" : "danger"}" data-user-id="${escapeHtml(user.id)}" data-status="${banned ? "active" : "banned"}">
                ${banned ? "恢复" : "拉黑"}
              </button>
            </div>
          </td>
        </tr>`;
    })
    .join("");
  $("#user-rows").innerHTML = rows || `<tr><td colspan="7" class="muted">暂无用户</td></tr>`;
}

/** 拉黑/恢复用户。 */
async function updateUserStatus(userId, status) {
  const label = status === "banned" ? "拉黑" : "恢复";
  if (!window.confirm(`确定要${label}这个用户吗？`)) return;
  try {
    await api(`/users/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    toast(`已${label}用户`);
    loadUsers($("#user-search").value.trim());
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 加载后台菜谱列表。 */
async function loadRecipes(keyword = "") {
  try {
    const query = keyword ? `?q=${encodeURIComponent(keyword)}` : "";
    const recipes = await api(`/recipes${query}`);
    renderRecipes(recipes);
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 渲染菜谱表格。 */
function renderRecipes(recipes) {
  const statusLabel = { draft: "草稿", published: "已发布", archived: "已下架" };
  const auditLabel = { pending: "待审核", approved: "已通过", rejected: "已驳回", none: "未审核" };
  const auditClass = { pending: "amber", approved: "green", rejected: "red", none: "" };
  const rows = recipes
    .map(
      (recipe) => `
        <tr>
          <td>
            <div class="user-name">${escapeHtml(recipe.title)}</div>
            <div class="user-sub">${escapeHtml(recipe.description || "")}</div>
          </td>
          <td>${escapeHtml(recipe.category)}</td>
          <td><span class="badge">${escapeHtml(statusLabel[recipe.status] || recipe.status)}</span></td>
          <td><span class="badge ${auditClass[recipe.audit_status] || ""}">${escapeHtml(auditLabel[recipe.audit_status] || recipe.audit_status)}</span></td>
          <td>${escapeHtml(recipe.ingredient_count)} / ${escapeHtml(recipe.step_count)}</td>
          <td>${escapeHtml(recipe.favorite_count)}</td>
          <td>${escapeHtml(fmtDate(recipe.created_at))}</td>
        </tr>`
    )
    .join("");
  $("#recipe-rows").innerHTML = rows || `<tr><td colspan="7" class="muted">暂无菜谱</td></tr>`;
}

/** 打开新增菜谱表单。 */
function openRecipeForm() {
  $("#recipe-form").classList.remove("hidden");
  $("#recipe-form").scrollIntoView({ behavior: "smooth", block: "start" });
}

/** 关闭新增菜谱表单并清空。 */
function closeRecipeForm() {
  $("#recipe-form").classList.add("hidden");
  $("#recipe-form").reset();
}

/** 把“名称,数量,单位,角色”文本解析成接口需要的食材数组。 */
function parseIngredients(text) {
  const roleMap = { 主料: "main", 辅料: "secondary", 调料: "seasoning", 可选: "optional" };
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [name, amount, unit, role] = line.split(/[,，]/).map((part) => part.trim());
      return {
        name,
        amount: amount ? Number(amount) : null,
        unit: unit || null,
        role: roleMap[role] || role || "main",
      };
    })
    .filter((item) => item.name);
}

/** 提交新增菜谱。 */
async function submitRecipe(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const ingredients = parseIngredients(data.get("ingredients") || "");
  const steps = String(data.get("steps") || "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((content) => ({ content }));

  if (ingredients.length === 0) return toast("至少填写一个食材", "error");
  if (steps.length === 0) return toast("至少填写一个步骤", "error");

  const payload = {
    title: data.get("title"),
    description: data.get("description") || null,
    category: data.get("category"),
    difficulty: data.get("difficulty"),
    prep_min: Number(data.get("prep_min") || 5),
    cook_min: Number(data.get("cook_min") || 15),
    servings: Number(data.get("servings") || 1),
    calories: data.get("calories") ? Number(data.get("calories")) : null,
    tags: String(data.get("tags") || "")
      .split(/[,，]/)
      .map((tag) => tag.trim())
      .filter(Boolean),
    ingredients,
    steps,
    publish: form.elements.publish.checked,
  };

  try {
    const recipe = await api("/recipes", { method: "POST", body: JSON.stringify(payload) });
    toast(recipe.audit_status === "pending" ? "已保存，等待审核" : "菜谱已发布");
    closeRecipeForm();
    await loadRecipes($("#recipe-search").value.trim());
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 加载待审核菜谱。 */
async function loadReviews() {
  try {
    const reviews = await api("/reviews");
    renderReviews(reviews);
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 渲染待审核卡片。 */
function renderReviews(reviews) {
  if (!reviews.length) {
    $("#review-list").innerHTML = `<div class="panel muted">暂无待审核菜谱。</div>`;
    return;
  }
  $("#review-list").innerHTML = reviews
    .map(
      (recipe) => `
        <div class="review-card">
          <h3>${escapeHtml(recipe.title)}</h3>
          <p>${escapeHtml(recipe.description || "暂无简介")}</p>
          <div class="tags">
            ${(recipe.ingredient_tags || []).map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`).join("")}
          </div>
          <div class="user-sub">食材 ${escapeHtml(recipe.ingredient_count)} · 步骤 ${escapeHtml(recipe.step_count)} · 创建于 ${escapeHtml(fmtDate(recipe.created_at))}</div>
          <div class="actions">
            <button data-review-id="${escapeHtml(recipe.id)}" data-action="approve">通过并发布</button>
            <button class="danger" data-review-id="${escapeHtml(recipe.id)}" data-action="reject">驳回</button>
          </div>
        </div>`
    )
    .join("");
}

/** 审核菜谱：通过直接发布，驳回要求填写原因。 */
async function reviewRecipe(recipeId, action) {
  let note = null;
  if (action === "reject") {
    note = window.prompt("请输入驳回原因（会记录在后台）：");
    if (note === null) return;
  }
  try {
    await api(`/recipes/${recipeId}/review`, {
      method: "POST",
      body: JSON.stringify({ action, note }),
    });
    toast(action === "approve" ? "已通过并发布" : "已驳回");
    await loadReviews();
    await loadStats();
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 加载功能开关。 */
async function loadConfig() {
  try {
    const config = await api("/config");
    $("#flag-plaza").checked = config.plaza_enabled;
    $("#flag-ads").checked = config.plaza_ads_enabled;
    $("#flag-ugc").checked = config.ugc_submission_enabled;
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 保存功能开关。 */
async function saveSettings() {
  try {
    const config = await api("/config", {
      method: "PATCH",
      body: JSON.stringify({
        plaza_enabled: $("#flag-plaza").checked,
        plaza_ads_enabled: $("#flag-ads").checked,
        ugc_submission_enabled: $("#flag-ugc").checked,
      }),
    });
    $("#flag-plaza").checked = config.plaza_enabled;
    $("#flag-ads").checked = config.plaza_ads_enabled;
    $("#flag-ugc").checked = config.ugc_submission_enabled;
    toast("功能开关已保存");
  } catch (error) {
    toast(error.message, "error");
  }
}

/** 绑定所有交互事件。 */
function bindEvents() {
  $("#login-form").addEventListener("submit", (event) => {
    event.preventDefault();
    $("#login-error").textContent = "";
    const token = $("#token-input").value.trim();
    if (!token) return;
    loginWithToken(token);
  });

  $("#logout-btn").addEventListener("click", logout);

  $("#nav").addEventListener("click", (event) => {
    const button = event.target.closest(".nav-item");
    if (button) switchTab(button.dataset.tab);
  });

  $("#user-refresh").addEventListener("click", () => loadUsers($("#user-search").value.trim()));
  $("#user-search").addEventListener("keydown", (event) => {
    if (event.key === "Enter") loadUsers($("#user-search").value.trim());
  });
  $("#user-rows").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-user-id]");
    if (button) updateUserStatus(button.dataset.userId, button.dataset.status);
  });

  $("#recipe-refresh").addEventListener("click", () => loadRecipes($("#recipe-search").value.trim()));
  $("#recipe-search").addEventListener("keydown", (event) => {
    if (event.key === "Enter") loadRecipes($("#recipe-search").value.trim());
  });
  $("#new-recipe-btn").addEventListener("click", openRecipeForm);
  $("#cancel-recipe").addEventListener("click", closeRecipeForm);
  $("#recipe-form").addEventListener("submit", submitRecipe);

  $("#review-refresh").addEventListener("click", loadReviews);
  $("#review-list").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-review-id]");
    if (button) reviewRecipe(button.dataset.reviewId, button.dataset.action);
  });

  $("#save-settings").addEventListener("click", saveSettings);
}

// 启动：有本地令牌就自动登录，否则显示登录页。
document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  if (state.token) {
    loginWithToken(state.token);
  } else {
    showLogin();
  }
});
