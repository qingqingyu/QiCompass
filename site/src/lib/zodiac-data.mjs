// 生肖数据的组件侧统一入口(TASK-46.3):读 zodiac.json 与 terms.json,调一次 createZodiac
// 做两份数据的一致性校验。组件 / 页面都从这里取 `Z`(不要各自读 JSON 另建查表);
// 纯函数与校验在 ./zodiac.mjs(那里不 import JSON,裸 Node 可测)。
import zodiacJson from "../data/zodiac.json";
import terms from "../data/terms.json";
import { createZodiac } from "./zodiac.mjs";

export const Z = createZodiac(zodiacJson, terms.groups);
