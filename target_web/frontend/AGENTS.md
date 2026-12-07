# AGENTS

## 技术栈

- 前端使用原生 HTML、JavaScript、CSS；不引入 React、TypeScript、Vite 或组件库，不需要前端构建工具。
- 首页在 `index.html`，交互在 `js/app.js`；外链目录与分类页在 `links/`，共享交互在 `js/link-lab.js`。样式复用 `css/style.css` 的变量，分类页补充样式在 `css/link-lab.css`；设计约定见 `../DESIGN.md`。
- `../build.sh` 整理 `html/` 和 `nginx/` 临时产物上下文，再独立构建 Nginx 镜像；Dockerfile 只复制运行文件，不运行编译命令。Nginx 配置在 `nginx/`，不得复制进静态公开目录。
- Nginx 将 API 代理到 `backend:8000`，通过 Docker DNS 解析跟踪后端地址变化。
- `TARGET_WEB_MAIN_HOST` 是用户入口，默认 `www.tools-tw-main.com`。`TARGET_WEB_LINKS_HOST` 为受控外链、外部资源和固定站外重定向提供目标，默认 `www.tools-tw-links.com`。每项接受一个小写 DNS 名称，两个名称必须不同。两个域名和 IP 入口共用首页、分类页及同源 API，缺失路径保留 404。`site-domains.sh` 供容器、证书与部署共用，构建和离线包均须携带。启动脚本按角色替换静态产物与 Nginx 模板中的占位符。
- IP 分类从主域名进入。“外站 IP 链接（内网）”使用 `TARGET_WEB_HOST` 中的宿主机 IPv4，分别提供 HTTP 和 HTTPS 样例，与证书共用地址校验器。“外站 IP 链接（公网）”固定为 `https://1.1.1.1/cdn-cgi/trace`，点击时访问，清单中的预期状态为 null。两组样例的 `scope` 均为 `external`，`ip_group` 分别为 `internal` 和 `public`。
- 对外映射 `38080:8080` 与 `38443:8443`，同时提供 HTTP 与 HTTPS；容器内 HTTP 8080 也用于健康检查。本机 IP 证书由宿主机生成并只读挂载，证书与私钥不进入镜像。

## 中文

- 界面文字须有简体中文。
- 技术标识不得作为唯一说明；HTTP 方法、路径、响应头等技术内容配合中文用途或标题展示。

## 代码与交互

- 接口列表从后端 `/api` 加载，不硬编码模拟响应；使用同源相对路径发起真实请求。
- 外链演示使用真实 `/lab/` 请求及 `fixtures/` 资源。表单通过原生 action 提交到外链测试域名，WebSocket 使用真实 WS/WSS 连接。HTTP 页面提供 WS 38080 与 WSS 38443，HTTPS 页面只启用 WSS。域名资源默认使用 HTTPS。
- `../scripts/generate-link-pages.py` 是分类 HTML 与 `links/cases.json` 的生成来源，修改页面内容后同步生成产物；普通镜像构建不运行生成器。演示资源生成器与许可证见 `fixtures/SOURCES.md`。
- 13 个分类共用 `/links/cases.json`，顶层 `round` 标识巡检轮次。监测样例直接写入页面跳转、CSS 或重定向分类，沿用固定编号，`category` 和 `page` 对应实际来源。第二轮快照随镜像存放在公开目录外，选用后再注入部署域名。重定向入口和最终目标均使用外链测试域名。目录导航、面包屑和页面公共资源使用站内相对路径。
- 每轮从 `cases` 生成 `targets` 索引，按完整 `target` 地址精确去重，同一目标按来源页保留全部样例编号。目录及分类卡片用本轮索引统计目标数，不同方法和触发方式由原样例记录保留。
- 直接加载或经 `@import` 导入的外部样式表统一标为 `visibility=background`，隐藏导航标为 `visibility=hidden`。HTTP 状态写入 `expected_status`，软 404 用 `expected_health=soft-404` 和 `expected_text` 记录目标正文的判断依据。
- 指向网页的外链样例使用独立的 URL 路径和 HTML 文档，页面标题与正文须对应样例。嵌入页和重定向的最终页遵循相同约定。分类页的导航样例和外部脚本地址直接写入 HTML。资源访问链接使用 `target="_blank" rel="noopener"` 在新标签页打开，文件沿用浏览器下载行为。
- GET、HEAD、POST、PUT、PATCH、DELETE、OPTIONS 由浏览器直接发送；TRACE、CONNECT 经 `/api/invoke` 后端代发，并明确显示调用方式及目标状态。
- 请求期间禁用重复发送，展示等待、失败、超时和重试状态；状态不能只用颜色表达。
- 动态内容通过 `textContent` 等安全 DOM API 渲染，不将服务器响应作为 HTML 插入。
- 使用原生可访问控件、语义标题和可见键盘焦点；请求结束后合理保留焦点；窄屏跳到结果区域时同步移动焦点。
- 使用 `css/style.css` 已有主题变量；维护浅色、深色与窄屏布局，不新增平行样式系统。

## 验证与命令

- 当前没有 pnpm、ESLint、TypeScript 或前端打包脚本，不套用 FutureConsole 的框架检查命令。
- JavaScript 基础语法检查可在本目录使用 `node --check js/app.js` 与 `node --check js/link-lab.js`（需已安装 Node.js）；不得为纯语法检查擅自安装依赖。
- Nginx 配置修改后，在已有前端容器中可用 `TARGET_WEB_IMAGE_TAG="$(../build.sh --print-tag)" docker compose -f ../compose.yaml exec -T frontend nginx -t` 检查语法。若容器未加载修改，在获准重建后检查。
- 实际构建镜像、启动服务和浏览器验证的授权遵循根目录规范；单个前端服务构建命令在 `target_web/` 中为 `./build.sh --frontend-only`。
