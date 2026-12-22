/// <reference types="astro/client" />
// Vite 的 ?url 资源导入(TASK-45.3:城市数据 cities.json 懒加载,脚本拿到的是构建期带 hash 的产物网址)
declare module "*.json?url" {
  const url: string;
  export default url;
}
