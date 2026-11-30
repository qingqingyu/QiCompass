// reachability.mjs 的类型声明(裸 Node 与 Vite 共用一份实现,TS 侧经此拿到
// 类型;可达口径与 launch.json 开关语义的完整说明见 reachability.mjs 头注)。

/** 站内路径(带语言前缀的完整路径,如 "/en/day-master/jia-wood")是否可达:
 *  静态路由(pages/ 实际存在)∨ 已发布内容页,且所属 launch.json 分区已上线。 */
export function isReachable(pathname: string): boolean;

/** 供诊断:可达路由全集快照(进程内缓存,勿改写)。 */
export function knownReachableRoutes(): Set<string>;
