# Target Web design

## Purpose and scope

Target Web 是局域网 HTTP 方法与外链检测靶机。主要操作是选取接口、真实发出请求、阅读响应，以及按分类访问可扫描的链接和资源样例。保留现有 Target Web 标题、系统字体、浅蓝灰色调及深色模式。页面使用原生 HTML、CSS、JavaScript，无组件库和构建框架。

## Layout and hierarchy

页面最大宽度 1200px，顶部为标题、HTTP 38080 与 HTTPS 38443 入口和当前地址。前端发布 `38080:8080` 与 `38443:8443`，切换协议时保留当前主机名。桌面正文为接口列表与响应面板两栏，间距 24px；响应面板保持在视口顶部 24px。800px 及以下改为单列，点击请求时滚动到响应面板，并提供返回列表链接。接口是带分隔线的完整可点击行。

外链二级目录使用 13 行分类列表，每个三级页包含面包屑、分类导航和技术特征分区。桌面分类导航位于左侧，800px 及以下转为正文前的紧凑导航。原始 HTML 保留链接与资源地址，方便静态扫描。域名分类页展示样例域名地址，IP 分类页展示宿主机 IPv4 和固定公网诊断链接。

用户从主域名进入首页和分类页。站内导航使用相对路径，域名样例的资源、表单和重定向入口使用独立的外链测试域名。目录页展示两个域名及其解析要求。两个域名共用现有路由，缺失资源保留真实错误状态。

## Tokens and source of truth

运行时 token 唯一来源为 `frontend/css/style.css` 的 `:root`；此文件记录设计意图。新增界面必须复用这些 CSS 变量，不添加平行主题配置。

所有 HTML 页面的标签页图标统一为 Tabler `brand-feedly` SVG，24×24、描边色 `#0d8e91`，通过 `link[rel=icon]` 的 `data:image/svg+xml` URL 内嵌。首页直接声明，目录、分类、落地、嵌入和跳转页由 `scripts/generate-link-pages.py` 的公共模板声明。

| Token | Light | Dark | 用途 |
| --- | --- | --- | --- |
| `--page` | #f1f5f8 | #10222d | 页面背景 |
| `--surface` | #ffffff | #193240 | 面板背景 |
| `--surface-subtle` | #f5f8fa | #142b38 | 代码与弱背景 |
| `--text` | #183044 | #e2edf3 | 主文字 |
| `--muted` | #46687d | #a7c2d2 | 辅助说明 |
| `--border` | #cddbe4 | #395362 | 分隔线 |
| `--accent` | #005f91 | #81d5fc | 链接、方法与选中状态 |
| `--focus` | #0096c7 | #81d5fc | 3px 键盘焦点 |
| `--selected` | #eaf4fb | #224458 | 当前接口背景 |
| `--success` / `--success-bg` | #216349 / #eaf5ef | #9ee1bd / #203f35 | 2xx 响应 |
| `--warning` / `--warning-bg` | #805000 / #fff3d6 | #f4ce83 / #453a25 | CONNECT 预期 501 |
| `--error` / `--error-bg` | #a32632 / #ffedf0 | #ffb0b9 / #482e38 | 失败与错误 |

字体：正文 system-ui；请求、响应和端口使用 `--mono`。标题 32–48px，面板标题 19px，接口路径 13px，辅助信息与代码 12px。间距使用 4、8、12、16、20、24、28、32、48px。面板圆角 12px，输入式代码块与协议链接 6px，状态标识 5px。

## Components and state ownership

`index.html` 拥有页面结构、导航、列表容器、结果区域；`app.js` 拥有目录加载、列表按钮、请求状态、响应渲染。列表内容唯一来源是后端 `/api`。禁止用预置数据模拟响应。所有动态文字通过 `textContent` 设置。

接口行使用原生 button，`aria-pressed` 表示当前选中项。请求中禁用重复发送，结果区 `aria-busy` 配合独立状态文本。加载目录失败可刷新；请求失败、超时可重试；HEAD 空正文与 CONNECT 预期 501 显式解释。TRACE/CONNECT 标注后端代发，并区分入口 HTTP 状态和目标响应状态。

`scripts/generate-link-pages.py` 生成分类 HTML、辅助落地文档和样例清单。每个网页样例使用独立路径和对应的 HTML 文件，导航、内网 IP、嵌入和重定向的落地页都遵循这一约定。清单用 `final_target` 标明跳转入口对应的最终页面。

导航页的正文包含可点击的外站链接。JavaScript 页在 HTML 中声明外部脚本和模块入口，模块通过 `import` 加载依赖。`js/link-lab.js` 处理 API 请求、表单状态和 WS/WSS 连接。Fetch/XHR 超时 8 秒。原生表单在命名 iframe 展示实际响应，跨站表单的 HTTP 状态可在浏览器网络面板查看。WS/WSS 展示连接、回显、关闭与错误状态。HTTPS 页面禁用明文 WS，提示通过 HTTP 入口测试。

资源访问链接统一使用 `target="_blank" rel="noopener"`。三级页标题区告知新标签页行为，文件由浏览器按附件响应下载。分类、面包屑与返回入口用于页面导航。交互遇到网络错误时提供可读反馈，演示字体仅作用于对应样例段落。

IP 分类分为“外站 IP 链接（内网）”与“外站 IP 链接（公网）”。内网分区通过 HTTP 和 HTTPS 访问宿主机 IPv4，前端启动时将地址写入静态 HTML 与清单。公网链接固定为 `https://1.1.1.1/cdn-cgi/trace`，点击时访问。

## Accessibility and verification

保留语义化标题、导航、跳转链接、键盘焦点和 live status。代码块可键盘聚焦滚动；窄屏不依赖横向滚动阅读。状态同时使用文字和颜色，不使用动画传递关键信息，滚动即时完成以避免运动干扰。交付前运行静态 UI 审计、浏览器实际点击九种方法，检查窄屏、键盘操作和失败恢复；静态审计不能替代浏览器验证。
