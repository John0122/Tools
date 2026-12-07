# Target Web 外链检测样例

一个二级目录页包含 12 个按 HTML 技术特征组织的分类页和 1 个 IP 地址链接分类页。监测样例按技术特征并入已有分类，演示使用真实资源和后端行为。

## 页面与样例

- `/links/` 为二级目录；三级路径为 `/links/{navigation,javascript,css,images,media,api,websocket,iframe,downloads,fonts,forms,redirects,ip-address}/`。
- 复用原有蓝灰主题、系统字体、深色模式与键盘焦点。目录使用列表，测试页使用章节、样例编号、技术标签和实际演示区域。
- 所有 HTML 页面使用与首页一致的内嵌 SVG 标签页图标（Tabler `brand-feedly`，`#0d8e91`）；生成器的目录、分类与辅助页面模板统一输出 `link[rel=icon]` 的 `data:` URL，不新增网络资源请求。
- 导航页用 `a[href]` 演示友情链接、外部文章、帮助导航和社交资料页，每轮同时提供 10 条监测样例。JavaScript 页加载外部 SDK、模块入口及其依赖。
- 前 12 类的样例使用外链测试域名，表单提交地址、重定向入口及其最终目标均在该域名上。IP 分类通过内网与公网两个地址展示字面 IPv4 外链。
- 每个指向有效网页的样例使用独立的 URL 路径和 HTML 文件。4 个基础导航目标在 `/fixtures/navigation/`，监测资料与公告在 `/fixtures/monitoring/`，7 个成功跳转的最终页面在 `/fixtures/redirects/`。
- 机器可读清单通过固定编号记录各样例的目标、触发方式与预期结果。`targets` 索引按完整 `target` 地址和来源页归集所有样例编号。目录和分类卡片从该索引统计不同目标数，重复引用可在目录中展开。跳转入口的 `target` 对应首跳，`final_target` 对应最终地址。
- 导航样例的 href 与脚本样例的 src 均可从原始 HTML 提取。交互请求的结果来自实际响应。
- 三级页的资源访问链接和重定向入口设置 `target="_blank" rel="noopener"`，文件按浏览器下载行为处理。

## 外链监测对照

- 两轮共用主域名的 `/links/` 入口和 `/links/cases.json`。清单用 `round` 标识轮次，每轮 13 类共 67 条样例引用 61 个不同目标。每轮 12 条监测样例中，10 条在页面跳转分类，后台样式表在 CSS 分类，跳转失效样例在重定向分类。
- 可达性对照包含正常资料、真实 404 和 410，以及固定的 302 跳至 410。软 404 的 HTTP 状态为 200，清单另用 `expected_health` 和 `expected_text` 记录错误正文。外部样式表的可见性为 `background`，隐藏导航为 `hidden`。
- 上期活动简报仅第一轮有来源链接，开放日报名指南仅第二轮有来源链接。两份目标资料始终可访问。场馆开放时间与团体预约指南两轮都保留原链接，目标分别由 200 变为 404、由 404 恢复为 200。友情链接更换目标，固定地址的公告只更换正文。
- `TARGET_WEB_MONITOR_ROUND` 只接受 1 或 2。首次默认 1，源码与离线升级优先保留前端当前轮次。每次部署从第一轮镜像文件开始。选择第二轮时覆盖目录、导航分类页、清单与公告，发布预约指南并撤下开放时间文件，再替换域名。

## IP 地址链接

- 从主域名进入 `/links/ip-address/`。页面只展示宿主机 IPv4 和固定公网 IP 两类链接，URL 直接写入字面地址。
- “外站 IP 链接（内网）”使用 `TARGET_WEB_HOST`，HTTP 38080 和 HTTPS 38443 分别打开 `/fixtures/ip-address/http.html` 和 `/fixtures/ip-address/https.html`。“外站 IP 链接（公网）”固定为 `https://1.1.1.1/cdn-cgi/trace`，由生成器将完整 URL 写入 HTML 与清单。
- 部署脚本检测默认路由的 IPv4，多网卡时支持 `--host`。证书和前端校验同一个裸 IPv4 地址，前端启动时将其写入静态页面与清单。
- IP 页使用原生链接。公网目标点击时访问，清单中的 `expected_status` 为 null。
- IP 分类包含 2 条内网样例和 1 条公网样例，`ip_group` 分别为 `internal` 和 `public`。从主域名访问字面 IPv4 时，链接的 `scope` 为 `external`。
- 使用原生链接和既有章节、导航、主题；复用生成器与双容器结构，不引入额外依赖或代理接口。

## 服务端

- Go 8000 负责 `/lab/rest`、`/lab/graphql`、`/lab/form`、`/lab/ws`、`/lab/status/{404,410}`、`/lab/redirect/{状态码}/{internal,external}/{ok,missing}`。
- REST 回显有限的演示参数；表单解析 GET、urlencoded 和 multipart POST，不保存数据；GraphQL 使用固定演示 Schema；WebSocket 提供真实文本回显、心跳、限时连接和正常关闭。
- JSON/表单输入限制 16 KiB，WebSocket 消息限制 4 KiB；固定演示目标，不接受任意重定向 URL。
- `/lab/` 的 CORS 只允许配置的主站与测试站来源；WebSocket 在协议升级前独立检查 Origin。
- Nginx 提供静态资源、下载响应头、媒体 Range 与 MIME；使用 WebSocket 专用代理配置。
- 状态接口返回请求的 404 或 410。缺失的 API、资源和页面返回真实的错误状态。

## 外站与构建

- 主站入口为 `TARGET_WEB_MAIN_HOST`，默认 `www.tools-tw-main.com`。受控外链及外部资源使用 `TARGET_WEB_LINKS_HOST`，默认 `www.tools-tw-links.com`。宿主机 IP 与 localhost 也可访问主站。Nginx 对外映射 `38080:8080` 与 `38443:8443`，HTTP 8080 同时用于容器健康检查。
- IP 与域名入口的根路径均直接提供完整靶机首页，域名站点同步提供 `/links/`、静态资源、`/api`、`/lab/` 和 `/healthz`，与 IP 入口的路由一致；保留现有演示资源路径及真实 404/410。
- 清单用 `main_origin` 表示主域入口，`external_origin` 表示外链测试域名。样例的 `scope` 以主域名为参照。
- 每个域名独立取默认值，只接受一个小写 DNS 名称，可有两端空格或制表符。两个名称须不同，列表、换行、URL、端口、IP、路径和通配符均导致启动失败。
- 两个域名共用 Nginx 虚拟主机。站内导航保留当前访问域名，静态站外样例和后端的固定站外重定向指向外链测试域名。
- 证书 SAN 覆盖宿主机 IP、回环地址和两个域名。复用前逐个校验，缺少任一必需地址时重签。访问设备需将两个域名解析到部署主机。
- 部署、证书与前端共用 `site-domains.sh`，镜像与离线包均包含此文件。后端按相同规则校验两个环境变量。每次部署都从环境读取配置。
- 主站 IPv4 同时用于前端 IP 样例及后端来源白名单。CORS 与 WebSocket 对两个域名精确匹配 HTTP 38080 和 HTTPS 38443。HTTP 页面可测试 WS/WSS，HTTPS 页面仅启用 WSS。
- 页面和演示资源保存在前端镜像；Go 继续在宿主机编译并打包到 scratch。只复制明确运行目录。
- 协议库使用需获准的 `graphql-go/graphql` 和 `coder/websocket`；不引入前端框架、Node 构建链或数据库。

## 验证

覆盖真实接口输入与错误、GraphQL 查询、WS/WSS 升级/回显/来源拒绝、CORS、固定跳转目标、所有分类页与资源、HTTPS 证书、404/410、媒体 Range、下载响应及浏览器交互。所有临时验收脚本在仓库外。
