# Tools

工具集合仓库，各工具放在独立目录中，并提供对应的构建、运行和使用说明。

## 工具列表

| 工具 | 用途 | 技术栈 | 文档 |
| --- | --- | --- | --- |
| `target_web` | Web 靶机，提供九种 HTTP 方法及 13 类外链样例，每轮 67 条样例对应 61 个不同目标，可对照链接增删、失效与恢复、软 404 和正文变化 | 原生 HTML / JavaScript / CSS、Go、Nginx、Docker Compose | [使用说明](target_web/README.md) |

## 快速启动 target_web

支持 macOS、Linux。宿主机需安装 Docker、Docker Compose v2（支持 `up --wait`）、OpenSSL 1.1.1 或更新版本，以及 Go 1.26.x。原生前端无需 Node.js 或前端打包工具。

在仓库根目录执行：

```bash
cd target_web
./target_web.sh up

# 多网卡或需要指定证书中的本机 IPv4 时
./target_web.sh up --host 192.168.5.10
```

启动脚本自动检测本机 IPv4，生成或复用 HTTPS 证书，分别构建前后端镜像，并等待两个容器健康。

| 入口 | 地址或端口 | 说明 |
| --- | --- | --- |
| 主站 HTTPS | `https://www.tools-tw-main.com:38443/` | 默认用户入口，自签名证书同时覆盖主域名、外链测试域名和宿主机 IP |
| 主站 HTTP | `http://www.tools-tw-main.com:38080/` | 明文访问，支持 WS 样例 |
| 后端 | `8000` | 仅供 Docker 内部网络访问，由前端 Nginx 代理 |

前端发布 `38080:8080` 与 `38443:8443`，同时提供 HTTP 和 HTTPS。

将 `www.tools-tw-main.com` 和 `www.tools-tw-links.com` 解析到部署 IP 后，从主域名 `https://www.tools-tw-main.com:38443/` 打开首页。受控站外链接、资源和站外重定向使用 `www.tools-tw-links.com`。[主域名与外链测试域名配置](target_web/README.md#主域名与外链测试域名)

自签名证书默认不受浏览器信任，证书配置与校验方式见 [HTTPS 证书说明](target_web/README.md#https-证书)。

页面支持 GET、HEAD、POST、PUT、PATCH、DELETE、OPTIONS、TRACE、CONNECT 九种方法，展示真实响应的状态码、耗时、响应头和正文。其中 TRACE、CONNECT 由后端向固定接口代发；CONNECT 返回 501 和方法说明，不建立隧道。

首页“外链检测”进入 `/links/` 目录。从主域名打开分类页，可测试外部资源、动态请求、GraphQL、WebSocket、表单与重定向。“外站 IP 链接（内网）”通过 HTTP 或 HTTPS 访问宿主机 IPv4，“外站 IP 链接（公网）”指向 `https://1.1.1.1/cdn-cgi/trace`。[IP 地址链接配置](target_web/README.md#ip-地址链接配置) · [外链检测页面](target_web/README.md#外链检测页面)

在“页面跳转外链”可核对隐藏导航和软 404。对比两轮还能看到链接新增或撤下、原地址失效或恢复、友情链接改址及公告正文变化。“CSS 外链”提供后台加载的样式表，“重定向外链”提供 302 跳至 410 的入口。各轮结果都在 `/links/cases.json` 核对。[两轮巡检说明](target_web/README.md#外链监测对照)

在 `target_web/` 目录中管理服务：

```bash
./target_web.sh upgrade # 从当前源码重建镜像，沿用部署地址并等待容器健康
./target_web.sh status  # 查看容器状态
./target_web.sh logs    # 查看服务日志
./target_web.sh down    # 停止并移除容器，保留证书
```

## 构建与目录

`target_web` 的构建过程参考 FutureConsole：在宿主机交叉编译 Go，整理原生前端静态文件，再用独立产物上下文构建两个运行镜像。前端使用 Nginx，后端使用 `scratch`；本机证书与私钥不进入镜像。

```text
Tools/
├── README.md                 # 仓库概览与使用入口
├── AGENTS.md                 # 仓库协作规范
├── LICENSE                   # MIT 许可证
├── docs/                     # 设计与实施文档
└── target_web/
    ├── frontend/             # 原生前端、Nginx 配置与前端 Dockerfile
    ├── backend/              # Go API 服务与后端 Dockerfile
    ├── scripts/              # 证书、分类页面与演示资源生成脚本
    ├── VERSION               # 前后端镜像共用的发布版本号
    ├── build.sh              # 编译产物并构建前后端镜像
    ├── package.sh            # 构建并导出双镜像离线部署包
    ├── deploy.sh             # 校验、导入离线包并部署
    ├── compose.yaml          # 双容器部署配置
    ├── target_web.sh         # 启动与管理入口
    └── README.md             # 完整使用说明
```

将服务部署到另一台机器时，在 `target_web/` 运行 `./package.sh --arch amd64`，复制生成的压缩包，解压后运行 `./deploy.sh`。后续升级可在新包解压目录执行 `./target_web.sh upgrade`。目标机器只需导入包内镜像。[离线打包与部署](target_web/README.md#离线打包与部署)

发布版本在 `target_web/VERSION` 中维护，默认用于构建、源码启动和离线打包。临时指定标签或目标架构的用法见[镜像编译与构建](target_web/README.md#镜像编译与构建)。

协作规范沿用 FutureConsole，并按本仓库调整：[仓库规范](AGENTS.md)、[前端规范](target_web/frontend/AGENTS.md)、[后端规范](target_web/backend/AGENTS.md)。

## 许可证

本项目采用 [MIT License](LICENSE)。演示媒体、字体和照片另见 [素材来源与许可证](target_web/frontend/fixtures/SOURCES.md)。
