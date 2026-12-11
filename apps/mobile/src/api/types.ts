/**
 * 前端 API 类型定义。
 * 字段与后端 `apps/api/app/schemas.py` 保持一致，改接口时两边一起改。
 */

/** 菜谱卡片：广场、搜索、收藏列表使用。 */
export interface RecipeCard {
  id: string;
  title: string;
  description: string | null;
  cover_image: string | null;
  category: string;
  cuisine: string;
  difficulty: string;
  prep_min: number;
  cook_min: number;
  total_min: number;
  servings: number;
  calories: number | null;
  /** 场景标签：快手菜、下饭菜、减脂餐等。 */
  tags: string[];
  /** 食材标签：番茄、鸡蛋、玉米等，用于卡片展示和搜索。 */
  ingredient_tags: string[];
  is_featured: boolean;
  favorite_count: number;
}

/** 菜谱食材：主料/辅料/调料/可选。 */
export interface RecipeIngredient {
  ingredient_id: string | null;
  name: string;
  raw_name: string;
  amount: number | null;
  unit: string | null;
  role: string;
  is_staple: boolean;
}

/** 菜谱步骤。 */
export interface RecipeStep {
  step_no: number;
  content: string;
  duration_min: number | null;
}

/** 菜谱详情：卡片 + 食材 + 步骤 + 来源。 */
export interface RecipeDetail extends RecipeCard {
  ingredients: RecipeIngredient[];
  steps: RecipeStep[];
  source_type: string;
  source_url: string | null;
  source_author: string | null;
  license: string | null;
  published_at: string | null;
  view_count: number;
  cook_count: number;
}

/** 广场分页返回。 */
export interface FeedResponse {
  items: RecipeCard[];
  next_cursor: string | null;
  scene: string;
}

/** 库存推荐：额外带主料匹配、缺料和临期食材。 */
export interface Recommendation extends RecipeCard {
  matched_main: number;
  total_main: number;
  missing_ingredients: string[];
  expiring_ingredients: string[];
}

/** 库存批次：已展开食材名、位置名和剩余天数。 */
export interface InventoryItem {
  id: string;
  ingredient_id: string;
  ingredient_name: string;
  category: string;
  quantity: number;
  unit: string | null;
  location_id: string | null;
  location_name: string | null;
  expiry_date: string | null;
  days_left: number | null;
  status: string;
  note: string | null;
}

/** 存放位置。 */
export interface Location {
  id: string;
  name: string;
  type: string;
  sort_order: number;
}

/** 家庭信息。 */
export interface Household {
  id: string;
  name: string;
  invite_code: string;
  member_count: number;
  locations: Location[];
}

/** 客户端功能开关。 */
export interface AppConfig {
  plaza_enabled: boolean;
  plaza_ads_enabled: boolean;
  ugc_submission_enabled: boolean;
  min_client_version: string;
  recipe_count: number;
}

/** 收藏/取消收藏结果。 */
export interface FavoriteStatus {
  favorited: boolean;
  favorite_count: number;
}

/** 登录返回的家庭摘要。 */
export interface AuthHousehold {
  id: string;
  name: string;
  invite_code: string;
}

/** 登录/注册/刷新的返回结构。 */
export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: {
    id: string;
    nickname: string;
    email: string | null;
  };
  household: AuthHousehold | null;
}
