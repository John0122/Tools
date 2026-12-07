# IP 地址链接分类实施计划

> 使用 `superpowers:executing-plans` 按已确认方案实施；权限以仓库规范和本次用户授权为准。

**目标**　从主域名进入 `/links/ip-address/`，访问宿主机 IPv4 样例和固定公网诊断链接。

**结构**　复用页面生成器、分类导航和现有样式。生成器将完整公网诊断 URL 写入静态 HTML 和样例清单，前端启动时填入宿主机 IPv4。

**技术：** 原生 HTML、Python 生成器、POSIX Shell/AWK、Docker Compose，不新增运行依赖。

**依据：** `docs/superpowers/specs/2026-11-23-link-lab-design.md` 及用户已确认的新增分类方案。

## 约束

- 宿主机地址使用 `TARGET_WEB_HOST`，由启动脚本自动检测或 `--host` 指定。证书、HTTP 38080 和 HTTPS 38443 样例共用这个 IPv4 地址，两个样例分别打开 `/fixtures/ip-address/http.html` 和 `/fixtures/ip-address/https.html`。
- 公网链接固定为 `https://1.1.1.1/cdn-cgi/trace`，点击时访问，清单的预期响应状态为 null。
- 页面分为“外站 IP 链接（内网）”和“外站 IP 链接（公网）”。清单共登记三条 IP 链接，`scope` 都以主域名为参照，`ip_group` 区分内网与公网。
- 本地单元测试核对宿主机 IPv4、证书和静态样例，公网目标按页面与清单内的 URL 核对。

## 实施步骤

- [x] 编写宿主机裸 IPv4 校验及 IP 分类样例的单元测试。
- [x] 共用 IPv4 校验器，接入证书生成和前端启动时的 HTML/JSON 注入。
- [x] 扩展生成器、新分类页及清单，更新全部导航与首页分类数量。
- [x] 同步 README、设计约定及相关文档，执行基础检查并只读复核差异。

## 复核重点

- 公网链接的 `/cdn-cgi/trace` 路径在页面和清单中保留，不被根地址替换截断。
- 宿主机地址只接受无前导零的点分十进制 IPv4，非法值在写入证书和页面前被拒绝。
- 链接在服务端注入，不依赖浏览器 JavaScript；导航与生成清单一致。
