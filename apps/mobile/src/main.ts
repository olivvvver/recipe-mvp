/**
 * uni-app 入口文件。
 * 微信小程序和 H5 共用同一套 Vue3 代码。
 */

import { createSSRApp } from "vue";
import App from "./App.vue";

/** 创建应用实例，uni-app 会调用这个函数完成挂载。 */
export function createApp() {
  const app = createSSRApp(App);
  return { app };
}
