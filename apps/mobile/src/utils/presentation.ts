/**
 * 展示层工具：分类配色、emoji、到期文案和食材角色文案。
 * 这些函数只处理展示，不参与业务判断。
 */

/** 分类 → 封面配色 + emoji 的映射表。 */
const COVER_MAP: Record<string, { key: string; emoji: string }> = {
  素菜: { key: "green", emoji: "🥬" },
  荤菜: { key: "red", emoji: "🍖" },
  主食: { key: "amber", emoji: "🍚" },
  汤羹: { key: "blue", emoji: "🥣" },
  早餐: { key: "yellow", emoji: "🍳" },
  水产: { key: "teal", emoji: "🦐" },
  其他: { key: "gray", emoji: "🍽️" },
};

/** 返回分类对应的 CSS 配色 key。 */
export function coverKey(category: string): string {
  return COVER_MAP[category]?.key || "gray";
}

/** 返回分类对应的 emoji。 */
export function coverEmoji(category: string): string {
  return COVER_MAP[category]?.emoji || "🍽️";
}

/** 把剩余天数转成中文文案。 */
export function daysText(days: number | null): string {
  if (days === null || days === undefined) return "无保质期";
  if (days < 0) return `已过期 ${Math.abs(days)} 天`;
  if (days === 0) return "今天到期";
  if (days === 1) return "明天到期";
  return `${days} 天后到期`;
}

/** 根据剩余天数返回颜色 class：危险/警告/临期/安全。 */
export function daysClass(days: number | null): string {
  if (days === null || days === undefined) return "days-safe";
  if (days < 0) return "days-danger";
  if (days <= 3) return "days-warn";
  if (days <= 7) return "days-soon";
  return "days-safe";
}

/** 把食材角色转成中文标签。 */
export function roleLabel(role: string): string {
  return (
    {
      main: "主料",
      secondary: "辅料",
      seasoning: "调料",
      optional: "可选",
    }[role] || "食材"
  );
}
