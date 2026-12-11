/** Vite 配置：启用 uni-app 插件，开发服务监听 5173 端口。 */
import { defineConfig } from "vite";
import uni from "@dcloudio/vite-plugin-uni";

export default defineConfig({
  // uni-app 插件负责把 Vue 代码编译成 H5 / 微信小程序。
  plugins: [uni()],
  server: {
    host: "0.0.0.0",
    port: 5173,
  },
});
