# target_web

通过 Docker 运行的 Web 靶机。前端使用原生 HTML、JavaScript、CSS，由 Nginx 提供 HTTP/HTTPS 页面；Go 后端提供九种 HTTP 方法及外链检测所需的真实接口。前后端分别构建镜像、分别运行容器。

打开页面即可点击接口列表，真实发送请求，查看状态码、耗时、响应头和正文。

首页、外链目录、分类页及辅助 HTML 页面统一使用内嵌 SVG 标签页图标（Tabler `brand-feedly`，描边色 `#0d8e91`）；图标通过 `data:` URL 提供，不产生额外网络请求。生成页面由 `scripts/generate-link-pages.py` 同步维护。

## 部署结构

Docker Desktop 将前后端容器归入同一个 Compose 项目 `tools-target-web`。

```text
浏览器 ── HTTP :38080 / HTTPS :38443 ── frontend（Nginx）
                              ├── 首页、/links/、/fixtures/
                              └── /api、/lab/、/healthz ── backend（Go :8000）
```

| Compose 服务 | 镜像 | 固定容器名 | 产物准备 | 监听与职责 |
| --- | --- | --- | --- | --- |
| frontend | `tools-target-web-frontend:<标签>` | `tools-target-web-frontend` | 整理 `frontend/` 静态文件 | 发布 38080→8080、38443→8443，提供静态文件、TLS 和 API 反向代理 |
| backend | `tools-target-web-backend:<标签>` | `tools-target-web-backend` | 本机交叉编译 `backend/` | 仅在 Docker 网络内监听 8000，提供 API 与受限代发接口 |

外部通过 HTTP 38080 或 HTTPS 38443 访问页面和接口，两个入口提供相同内容，不强制跳转协议；容器内 HTTP 8080 同时用于健康检查。浏览器使用同源 `/api`，无需配置跨域。后端不包含源码、前端文件或本机 IP 证书/私钥，不发布宿主机端口。Nginx 通过 Docker DNS 自动跟踪后端容器地址变化。

```text
target_web/
├── frontend/
│   ├── index.html
│   ├── css/style.css
│   ├── js/app.js
│   ├── links/                 # 外链目录、13 个分类页和统一样例清单
│   ├── fixtures/              # 真实演示资源与素材许可证
│   ├── monitoring-round-2/    # 第二轮的目录、导航分类页、清单、公告和恢复的预约指南
│   ├── docker-entrypoint.d/   # 选择监测轮次并注入域名及 IP
│   ├── nginx/                 # 静态服务、HTTPS、反向代理配置
│   └── Dockerfile
├── backend/
│   ├── cmd/server/            # API 服务启动、关闭及测试
│   ├── internal/web/          # 方法描述、固定目标代发及测试
│   ├── internal/linklab/      # 外链样例接口、GraphQL、WebSocket
│   ├── go.mod
│   └── Dockerfile             # scratch 运行镜像，只复制二进制及公共 CA
├── scripts/generate-cert.sh
├── tests/                     # 证书、域名、IP 入口与镜像标签的单元测试
├── certs/                     # 本地生成，不入库、不进入构建上下文
├── DESIGN.md                  # 页面设计约定
├── VERSION                    # 前后端共用的发布版本号
├── build.sh                   # 本机编译、产物整理与双镜像构建
├── build/                     # 临时构建上下文，自动清理且不入库
├── package.sh                 # 构建并导出双镜像离线包
├── deploy.sh                  # 在解压目录校验、导入并部署
├── dist/                      # 离线压缩包，不入库
├── compose.yaml
└── target_web.sh
```

## 启动

宿主机需要 Docker、Docker Compose v2（支持 `up --wait`）和 OpenSSL 1.1.1 或更新版本。启动脚本支持 macOS、Linux；Linux 自动检测需要 `ip` 命令。完整构建需要本机 Go 1.26.x（与 `backend/go.mod` 一致到次版本），无需 Node.js 或 pnpm。运行已有镜像时无需 Go。构建前检查目标平台的 `nginx:1.31-alpine-slim`、`alpine:3.24`，本地缺失时才拉取。

```bash
cd target_web
./target_web.sh up

# 多网卡、VPN 或指定证书 IP 时
./target_web.sh up --host 192.168.5.10
```

脚本自动检测宿主机默认路由的 IPv4，也可用 `--host` 指定。证书和 IP 地址链接页使用同一地址。随后脚本生成或复用证书，通过 `build.sh` 构建两个镜像，并将端口发布到宿主机所有接口。两个容器健康后，终端输出主域名入口和外链测试目标。

**从旧分组迁移。** 如果 Docker Desktop 中的分组仍为 `target-web`，先在原部署目录执行以下命令，停止并移除旧项目的容器，释放固定容器名及端口。这会短暂中断服务，宿主机上的 `certs/` 目录会保留。

```bash
TARGET_WEB_IMAGE_TAG="${TARGET_WEB_IMAGE_TAG:-local}" docker compose -p target-web -f compose.yaml down --remove-orphans
```

然后在含新配置的目录启动 `tools-target-web`。源码部署执行 `./target_web.sh up`，本地已有对应版本的两个镜像时可用 `./target_web.sh up --no-build`。离线部署执行新包内的 `./deploy.sh`。沿用原来的宿主机 IP 和域名配置。若部署命令通过 `-p` 或 `COMPOSE_PROJECT_NAME` 显式指定项目名，也将它设为 `tools-target-web`。

直接使用 Compose 时，先准备镜像与证书：

```bash
export TARGET_WEB_HOST=192.168.5.10
export TARGET_WEB_MAIN_HOST=www.tools-tw-main.com
export TARGET_WEB_LINKS_HOST=www.tools-tw-links.com
./build.sh
./target_web.sh cert --host "$TARGET_WEB_HOST"
TARGET_WEB_IMAGE_TAG="$(./build.sh --print-tag)" docker compose up -d --no-build --force-recreate --remove-orphans --wait
```

直接使用 Compose 时，上述环境变量须在同一终端保留，以便后端允许实际主站来源。通常使用 `target_web.sh up --host ...` 自动传入即可。

### 升级

在源码目录执行以下命令，即可将当前工作区的改动部署到前后端。

```bash
./target_web.sh upgrade
```

源码升级使用 `VERSION` 中的标签重新构建两个镜像，也可用 `TARGET_WEB_IMAGE_TAG` 指定标签。同一标签也会重新构建。现有容器在构建期间继续运行，构建成功后才准备证书并替换容器。切换期间会短暂中断，命令等待前后端都健康后才返回成功。

离线升级时，先解压新包，再在**新包目录**执行同一命令。脚本校验包的完整性和架构，导入包内标签对应的两个镜像，并核对镜像 ID 后切换容器。

两种升级方式默认沿用当前 Compose 项目已部署的 IP、主域名、外链测试域名和前端监测轮次。脚本优先读取前端容器，再从后端补齐缺失的地址。显式传入的 `--host`、`TARGET_WEB_MAIN_HOST`、`TARGET_WEB_LINKS_HOST` 和 `TARGET_WEB_MONITOR_ROUND` 可覆盖对应设置，`TARGET_WEB_HOST` 也可指定 IP，`--host` 优先。没有现有配置时，脚本检测宿主机 IPv4，使用默认域名和第 1 轮。

证书取自脚本所在部署目录的 `certs/`。已有证书匹配且有效时直接复用。新包目录首次签发证书后，HTTPS 客户端需要信任新证书。

## 镜像编译与构建

前后端共用一个发布版本。发布时只需在 `VERSION` 中写一行 `主版本.功能版本.修复版本`，例如 `1.0.0`。构建、源码启动和离线打包默认使用该值。Docker Desktop 的 Tag 列和两个镜像的 `org.opencontainers.image.version` 都显示构建时选定的标签。[版本文件](VERSION)

构建和打包按 `--version`、环境变量 `TARGET_WEB_IMAGE_TAG`、`VERSION` 文件的顺序取第一个非空值。源码启动接受同一个环境变量。直接运行 Compose 时，用 `./build.sh --print-tag` 取出标签并传给 `TARGET_WEB_IMAGE_TAG`，如上面的启动命令所示。

构建流程参考 FutureConsole 的 `deploy/build.sh`、`deploy/backend.Dockerfile`、`deploy/web.Dockerfile`：

1. 检查 Docker 与 Go 版本，确定 Linux 目标架构，支持 `amd64`、`arm64`，默认与 Docker 服务一致。
2. 从两个 Dockerfile 读取、去重基础镜像，跳过 `scratch` 和命名阶段。按目标平台检查本地镜像，只对缺失的平台拉取；拉取失败或平台不符立即停止。
3. 在宿主机以 `CGO_ENABLED=0 GOOS=linux GOARCH=<架构> go build -trimpath -ldflags="-s -w"` 编译 Go。原生前端无需转译，按明确路径整理 HTML、JS、CSS 和 Nginx 配置。
4. 每个服务使用独立临时产物上下文 `build/context.<随机值>/<服务>/`。Docker 不接收 Go 源码、测试、规范或本机证书。
5. Dockerfile 只复制运行产物，不执行 `RUN`；后端运行于 `scratch`，从 Alpine 复制公共 CA，使用非 root 用户；前端运行于 Nginx。两个镜像都带 OCI 版本与提交号标签。
6. 使用当前 Docker context 的默认 builder，忽略 `BUILDX_BUILDER`，显式 `--pull=false`，复用已准备的基础镜像。构建结束或失败均清理临时上下文。

后端镜像没有 shell、Go 或 wget；健康检查由 `/server healthcheck` 请求本机 8000 端口完成。前端沿用 Nginx 主进程读取权限为 600 的 TLS 私钥，工作进程由官方配置以 nginx 用户运行。

```bash
./build.sh                       # 用 VERSION 中的发布版本构建两个镜像
./build.sh --print-tag           # 查看本次会使用的标签，无需 Docker
./build.sh --frontend-only       # 只构建前端，无需 Go
./build.sh --backend-only        # 只编译、构建后端
./build.sh --arch amd64          # 指定 Linux 目标架构
./build.sh --base-images         # 查看基础镜像标签，不构建
./build.sh --version dev-demo    # 指定两个镜像的标签

# 只运行已构建或 docker load 导入的镜像，不在运行机编译
TARGET_WEB_IMAGE_TAG=dev-demo ./target_web.sh up --no-build --host 192.168.5.10
```

Compose 通过 `pull_policy: never` 使用本地已构建的镜像。构建时由 `build.sh` 为两个 Dockerfile 分别准备产物目录。

## 离线打包与部署

`package.sh` 在构建机器生成离线压缩包，`deploy.sh` 在目标机器解压目录执行。运行包包含前后端两个镜像、Compose 配置、管理脚本、证书生成脚本、IP 与域名校验器和本说明；不包含 Go/前端源码、开发工具链、缓存及已有证书或私钥。静态页面及演示资源已包含在前端镜像中。

构建机器需要 Docker、Go 和 tar，以及 `sha256sum` 或 `shasum`。打包使用与构建相同的标签，默认架构取自 Docker 服务。目标机器架构不同时，通过 `--arch` 指定。

```bash
cd target_web
./package.sh --arch amd64       # 常见 x86_64 Linux 服务器
./package.sh --arch arm64       # ARM64 目标机器

# 指定镜像标签与输出目录
./package.sh --version lab-demo --arch amd64 --output ./dist/demo

# 镜像已由 build.sh 构建时，仅导出，不重新编译或拉取
./package.sh --version lab-demo --arch amd64 --no-build
```

默认产物为 `dist/target-web-<标签>-linux-<架构>.tar.gz`。已有同名包会报错，需更换标签或输出目录；脚本不会覆盖现有包。打包先检查两个镜像的 Linux 平台和 ID，再执行 `docker image save`，生成 `bundle.env` 元数据与 `SHA256SUMS` 文件校验清单，最后压缩并原子输出。失败或中断时清理本次临时目录；`dist/` 不进入 Git。

多平台镜像按目标架构检查；旧版 Docker 不支持指定平台检查时，回退到默认详情并继续核对架构。导出沿用兼容旧引擎的方式，镜像缓存含多个平台时，包内可能附带其他平台数据；部署仍要求目标机器与指定架构一致。相关参数见 Docker 的 [image inspect](https://docs.docker.com/reference/cli/docker/image/inspect/) 与 [image save](https://docs.docker.com/reference/cli/docker/image/save/) 文档。

将压缩包复制到目标机器后解压。目标机器需要 Bash、Docker、Compose v2（支持 `up --wait`）、OpenSSL 1.1.1 或更新版本、AWK、tar 和 `sha256sum`/`shasum`，无需 Go，也无需拉取基础镜像。支持 macOS/Linux 的 Linux 容器环境；目标 Docker 架构必须与包一致。

```bash
# 以版本 1.0.0 的 amd64 包为例
tar -xzf target-web-1.0.0-linux-amd64.tar.gz
cd target-web-1.0.0-linux-amd64
./deploy.sh

# 多网卡时指定用于证书和内网 IP 外链的宿主机地址
./deploy.sh --host 192.168.5.10
```

部署先校验包内文件、元数据、目标架构、两个域名及 Compose 配置，再导入镜像并核对镜像 ID，随后调用 `target_web.sh up --no-build`。本站 IP 自动检测失败时使用 `--host`。证书在解压目录的 `certs/` 生成或复用，两个容器健康后输出 HTTP 38080 和 HTTPS 38443 入口。

部署镜像标签固定取包内元数据。首次部署使用 `deploy.sh` 导入镜像，域名取自当前环境或默认值。包内执行 `target_web.sh up` 使用已导入的镜像。更新版本时，在新包目录执行 `target_web.sh upgrade`，导入新镜像并沿用已有部署地址。域名解析与证书信任由访问设备配置。

```bash
./target_web.sh status
./target_web.sh logs
./target_web.sh down
```

保留解压目录作为运行目录，前端通过只读挂载使用其中的证书。后续升级时，Compose 在 `tools-target-web` 分组内替换容器。使用 `deploy.sh` 重新部署时，自定义 IP 与域名由调用方再次传入。

## 页面与 API

页面从 `GET /api` 加载目录；点击列表发送请求，并展示返回结果。请求等待期间禁用重复点击，超过 10 秒显示超时错误；请求失败可再次点击重试，目录加载失败可点“刷新列表”。POST、PUT、PATCH 的页面示例请求体为 `{}`。

| 方法 | 描述接口 | 页面请求方式 | 目标响应 |
| --- | --- | --- | --- |
| GET | `/api/get` | 浏览器直接 GET | 200，获取资源说明 |
| HEAD | `/api/head` | 浏览器直接 HEAD | 200，无正文，说明位于 `X-Request-Description` |
| POST | `/api/post` | 浏览器直接 POST | 200，提交数据说明 |
| PUT | `/api/put` | 浏览器直接 PUT | 200，替换资源说明 |
| PATCH | `/api/patch` | 浏览器直接 PATCH | 200，更新资源说明 |
| DELETE | `/api/delete` | 浏览器直接 DELETE | 200，删除资源说明 |
| OPTIONS | `/api/options` | 浏览器直接 OPTIONS | 200，方法说明及 `Allow` |
| TRACE | `/api/trace` | 浏览器 POST `/api/invoke`，Go 真实代发 TRACE | 200，链路诊断说明 |
| CONNECT | `/api/connect` | 浏览器 POST `/api/invoke`，Go 真实代发 CONNECT | 501，隧道方法说明 |

[Fetch 标准](https://fetch.spec.whatwg.org/) 禁止浏览器直接发出 TRACE、CONNECT。页面明确标注“后端代发”：Go 向自身监听地址的固定描述接口发起真实 HTTP 请求，再返回实际状态、响应头和正文。此内部请求使用 HTTP；页面通过 HTTPS 访问时，浏览器到 Nginx 的连接仍使用 HTTPS。Nginx 入口也不接受原始 TRACE/CONNECT，外部测试这两种方法请使用 `/api/invoke`。

代发接口只接受 `{"method":"TRACE"}` 或 `{"method":"CONNECT"}`，不接受 URL、路径、认证信息或其他字段，不转发浏览器 Cookie/Authorization，不跟随重定向。请求体最多 1024 字节，内部请求超时 5 秒。成功取得目标响应时入口返回 HTTP 200，JSON 的 `status` 才是目标状态；页面将两者分别说明，CONNECT 的预期 501 不会被显示成 200。

普通描述响应：

```json
{
  "service": "target_web",
  "method": "POST",
  "path": "/api/post",
  "description": "POST 请求用于提交数据或创建资源；当前接口仅返回说明，不保存数据。"
}
```

代发响应结构：

```json
{
  "via": "backend",
  "method": "CONNECT",
  "path": "/api/connect",
  "status": 501,
  "headers": {"Content-Type": ["application/json; charset=utf-8"]},
  "body": "目标接口返回的原始正文字符串"
}
```

九种方法用于说明演示，不保存请求体、不修改或删除数据；TRACE 不回显请求头，CONNECT 不建立代理隧道。Go 后端也保留 `/api/request` 统一入口和标准 CONNECT 的 `host:port` 请求目标形式。Nginx 入口可直接访问其中七种浏览器允许的方法。

`GET /api` 或 `/api/` 返回完整目录及 `browser_mode`（`direct` / `relay`）。HEAD 的说明响应头使用 ASCII 英文，中文说明在目录中。OPTIONS 的 `Allow` 与当前路径一致：查询全部后端方法用 `/api/request`；专用路径返回该路径支持的方法。`/api/get` 也接受 HEAD，各描述路径均接受 OPTIONS。

未知 API 路径返回 404，不支持的方法返回 405 及 `Allow`。方法名区分大小写；当前集合为上述九种，不含 WebDAV 扩展方法。

```bash
curl --noproxy '*' --cacert certs/fullchain.pem https://127.0.0.1:38443/api
curl --noproxy '*' --cacert certs/fullchain.pem https://127.0.0.1:38443/api/get
curl --noproxy '*' --cacert certs/fullchain.pem -I https://127.0.0.1:38443/api/head
curl --noproxy '*' --cacert certs/fullchain.pem -X POST -H 'Content-Type: application/json' -d '{}' https://127.0.0.1:38443/api/post
curl --noproxy '*' --cacert certs/fullchain.pem -X PUT https://127.0.0.1:38443/api/put
curl --noproxy '*' --cacert certs/fullchain.pem -X PATCH https://127.0.0.1:38443/api/patch
curl --noproxy '*' --cacert certs/fullchain.pem -X DELETE https://127.0.0.1:38443/api/delete
curl --noproxy '*' --cacert certs/fullchain.pem -i -X OPTIONS https://127.0.0.1:38443/api/request
curl --noproxy '*' --cacert certs/fullchain.pem -H 'Content-Type: application/json' -d '{"method":"TRACE"}' https://127.0.0.1:38443/api/invoke
curl --noproxy '*' --cacert certs/fullchain.pem -H 'Content-Type: application/json' -d '{"method":"CONNECT"}' https://127.0.0.1:38443/api/invoke
curl --noproxy '*' --cacert certs/fullchain.pem -X PATCH https://127.0.0.1:38443/api/request
```

## 外链检测页面

首页的“外链检测”进入 `/links/`。目录显示当前轮次、全站去重后的目标数和 13 个分类各自的目标数。展开“重复引用的目标”可以查看哪些分类页引用了同一地址。例如，`sample.svg` 同时用于 CSS 背景、图片和视频封面，全站计为 1 个目标，保留 3 个来源页。

指向网页的样例使用独立路径。例如，外部文章打开 `/fixtures/navigation/article.html`，帮助导航打开 `/fixtures/navigation/help.html`。固定死链由状态接口返回 404 或 410。跨轮失效和恢复的资料由 Nginx 提供，文件存在时返回 200，缺失时返回 404。

可点击的网页外链、重定向入口和样例清单在新标签页打开。文件链接由浏览器按下载响应处理。面包屑和分类导航用于浏览各页。

| 三级路径（`/links/` 下） | 分类 | 实际样例 |
| --- | --- | --- |
| `navigation/` | 页面跳转 | 资料导航、隐藏链接、200/404/410、软 404，以及跨轮的链接增删、失效、恢复、改址和正文变化 |
| `javascript/` | JavaScript | `script[src]` 加载外部 SDK 和模块入口，`import` 加载模块依赖 |
| `css/` | CSS | 外部样式表、`@import`、背景 `url()` 及后台加载的合作方样式表 |
| `images/` | 图片 | PNG/JPG/GIF/SVG/WebP、picture/source、srcset |
| `media/` | 音视频 | MP4、MP3、M3U8、source、外站播放器 |
| `api/` | API | Fetch GET、XHR POST、GraphQL 查询与变量 |
| `websocket/` | WebSocket | WS / WSS 握手、文本回显、心跳、关闭 |
| `iframe/` | 嵌入页面 | 独立文档、地图示意、状态组件 |
| `downloads/` | 文件下载 | 有效 PDF/DOCX/ZIP/EXE 与附件响应头 |
| `fonts/` | 字体 | @font-face 加载 WOFF/WOFF2/TTF/OTF |
| `forms/` | 表单 | 向外链测试域名原生提交 GET、POST urlencoded/multipart |
| `redirects/` | 重定向 | HTTP 301/302/303/307/308、Meta Refresh、JS 跳转，以及首跳 302、最终返回 410 的入口 |
| `ip-address/` | IP 地址链接 | 外站 IP 链接（内网）的 HTTP、HTTPS 入口和一条公网 IP 诊断链接 |

`/links/cases.json` 每轮提供 61 个不同目标和 67 条样例，顶层 `round` 表示当前轮次。`targets` 按完整 `target` 地址精确去重，协议、主机、端口、路径和查询串都参与比较。`targets[目标地址][来源页]` 给出该页对应的样例编号列表。例如，`/lab/form` 只计 1 个目标，表单分类保留 GET、POST 文本和 POST 多段表单的 3 个编号。

`cases` 按样例编号保留来源分类与页面、技术特征、目标、请求方法、触发方式、可见性和预期 HTTP 状态。浏览器通过 `link[rel=stylesheet]` 或 `@import` 加载的外部样式表统一标为 `visibility=background`。以主域名为入口，所有样例的 `scope` 均为 `external`。IP 分类有 2 条 `ip_group=internal` 的内网链接和 1 条 `ip_group=public` 的公网链接。公网响应取决于目标服务，`expected_status` 为 null。

从分类页开始测试，使用清单核对发现的目标。跳转记录的 `target` 和 `expected_status` 对应首跳，`final_target` 是最终地址。例如，`/lab/redirect/302/external/ok` 返回 302，`Location` 指向外链测试域名的 `/fixtures/redirects/302.html`。发送 API 请求、提交表单和建立 WS/WSS 连接均有对应控件。

图片、字体、媒体和下载均为实际文件。`sample.exe` 是仅打印说明的 Windows 程序。M3U8 引用 MP3 Packed Audio 分片，播放需要原生支持 HLS 的浏览器。

### 外链监测对照

两轮都从主域名的 `/links/` 进入。每轮有 12 条带 `monitoring-` 编号的监测样例，其中 10 条在页面跳转分类。两份完整清单共有 68 个不同编号，每轮各有一条独有记录。保留第一轮清单，切换后按编号和来源页比较。

| 页面跳转分类中的链接 | 第一轮 | 第二轮 |
| --- | --- | --- |
| 上期活动简报 `monitoring-removed` | 来源页有链接，目标返回 200 | 来源页移除链接，目标仍返回 200 |
| 开放日报名指南 `monitoring-added` | 来源页未引用，目标可访问 | 来源页新增链接，目标返回 200 |
| 场馆开放时间 `monitoring-newly-broken` | 返回 200 | 同一地址返回 404 |
| 团体预约指南 `monitoring-restored` | 返回 404 | 同一地址恢复为 200 |
| 合作机构目录 `monitoring-partner` | 指向 `reading-room.html` | 链接文字相同，改为指向 `archive.html` |
| 合作服务公告 `monitoring-notice` | 公告写明到一楼服务台领取 | 同一地址仍返回 200，正文改为到二楼档案阅览室领取 |

导航页还有三条固定资料链接，分别返回 200、404 和 410。隐藏的合作方通讯录标为 `visibility=hidden`、`trigger=source-only`。往届活动手册 `monitoring-soft-404` 两轮都返回 200，正文提示资料不存在。清单分别用 `expected_status=200` 和 `expected_health=soft-404` 记录 HTTP 状态和内容判断，`expected_text` 给出预期正文，可与同样返回 200 的正常公告对照。

另外两条监测样例分别在 `/links/css/` 和 `/links/redirects/`。合作方样式表随页面加载，标为 `visibility=background`、`trigger=load`。重定向入口返回 302，跟随 `Location` 后返回 410，清单分别记录 `expected_status`、`final_target` 和 `expected_final_status`。

源码部署示例使用同一个宿主机 IP，两个轮次须沿用相同的主域名和外链测试域名。

```bash
# 第一次部署并记录第 1 轮巡检结果
TARGET_WEB_MONITOR_ROUND=1 ./target_web.sh up --host 192.168.5.10

# 第一次巡检结束后，复用相同镜像切到第 2 轮，再扫同一入口
TARGET_WEB_MONITOR_ROUND=2 ./target_web.sh up --no-build --host 192.168.5.10
```

离线包首次使用 `./deploy.sh` 导入镜像，此后也可用上述 `up --no-build` 切换。省略轮次的 `up` 使用第 1 轮，`upgrade` 优先沿用现有前端容器的轮次。切换会重建容器，待命令报告健康后再巡检。需要再次采集基线时，以轮次 1 运行同一条 `up --no-build` 命令。

### 主域名与外链测试域名

| 环境变量 | 默认域名 | 用途 |
| --- | --- | --- |
| `TARGET_WEB_MAIN_HOST` | `www.tools-tw-main.com` | 用户入口，访问首页、`/links/` 分类页和同源 API |
| `TARGET_WEB_LINKS_HOST` | `www.tools-tw-links.com` | 页面里的受控站外链接、外部资源和固定站外重定向的目标 |

两个域名共用部署 IP 和 Nginx 的 HTTP 38080、HTTPS 38443 入口。每个变量只接受一个小写 DNS 名称，两端可有空格或制表符。某项未设置或为空时，使用该项的默认域名。两个域名必须不同，列表、IP、URL、端口、路径、通配符和换行都会导致配置校验失败。

例如，主站使用 `site.lab.test`，外链测试使用 `assets.lab.test`，在部署终端执行以下命令。

```bash
export TARGET_WEB_MAIN_HOST=site.lab.test
export TARGET_WEB_LINKS_HOST=assets.lab.test
./target_web.sh up --host 192.168.5.10

# 离线部署时，在新包的解压目录使用上述环境变量执行 ./deploy.sh --host 192.168.5.10
```

使用旧配置 `TARGET_WEB_EXTERNAL_HOSTS` 的部署需要迁移。将原列表里用作外链的域名填入 `TARGET_WEB_LINKS_HOST`，将用户访问的域名填入 `TARGET_WEB_MAIN_HOST`。源码部署用 `up` 重新构建两个镜像，离线部署使用包含这两个配置项的新包。

在浏览器或扫描器所在设备上，把两个实际使用的域名都解析到部署主机。例如，采用默认域名且部署 IP 为 `192.168.5.10` 时，hosts 记录为

```text
192.168.5.10 www.tools-tw-main.com www.tools-tw-links.com
```

信任部署时生成的 HTTPS 证书后，从 `https://www.tools-tw-main.com:38443/links/` 进入测试。例如，“访问外链测试目标”会打开 `https://www.tools-tw-links.com:38443/fixtures/landing.html`。清单 `/links/cases.json` 的 `main_origin` 和 `external_origin` 分别标明主站和外链测试入口。通过宿主机 IP 访问主站时，受控外链也指向同一个外链测试域名。两个域名共用页面与接口，直接在外链测试域名下打开分类页时，指向该域名的资源会成为同源请求。

域名变化后，在每台访问设备更新 DNS 或 hosts，再用相应环境变量执行 `up` 或离线包的 `deploy.sh`。HTTPS 证书覆盖宿主机 IP 和两个域名。后端允许这两个域名的 CORS 和 WebSocket 来源。HTTP 页面支持 WS 38080 和 WSS 38443，HTTPS 页面使用 WSS。使用代理时，将部署 IP 和两个域名加入直连列表。命令行也可用 `--resolve` 指定本次访问的地址。

```bash
curl --noproxy '*' --cacert certs/fullchain.pem \
  --resolve www.tools-tw-links.com:38443:192.168.5.10 \
  https://www.tools-tw-links.com:38443/fixtures/landing.html
```

### IP 地址链接配置

从主域名打开 `/links/ip-address/`，可以点击两类直接写出 IPv4 地址的链接。

| 分组 | 地址来源 | 访问目标 |
| --- | --- | --- |
| 外站 IP 链接（内网） | `TARGET_WEB_HOST`，由启动脚本自动检测或 `--host` 指定 | 通过宿主机 IPv4 访问同一套 `target_web`，HTTP 使用 38080，HTTPS 使用 38443 |
| 外站 IP 链接（公网） | 固定为 `https://1.1.1.1/cdn-cgi/trace` | 点击后打开公网诊断文本，实际响应取决于网络和目标服务 |

内网 HTTP 和 HTTPS 样例分别打开 `/fixtures/ip-address/http.html` 和 `/fixtures/ip-address/https.html`。例如，宿主机 IPv4 为 `192.168.5.10` 时，从主域名的 IP 分类页点击“通过 HTTPS 访问内网 IP”，会打开 `https://192.168.5.10:38443/fixtures/ip-address/https.html`。证书同时覆盖主域名和宿主机地址。

前端启动时将宿主机 IPv4 写入 HTML 和 `cases.json`。宿主机地址变化后，重新执行 `./target_web.sh up` 即可更新。多网卡可用 `--host` 指定地址。直接使用 Compose 时，通过 `TARGET_WEB_HOST` 提供裸 IPv4，省略时默认为 `127.0.0.1`，仅适合同机访问。

### 后端样例契约

| 接口 | 方法 | 行为 |
| --- | --- | --- |
| `/lab/rest` | GET/HEAD/POST | 查询或 JSON 中的 name/message 原样返回，不保存 |
| `/lab/graphql` | POST JSON | Query service、article(id: ID!)、echo(message: String!)；有效 article ID 为 intro，未知 ID 为 null；无效查询返回 400 |
| `/lab/form` | GET/HEAD/POST | GET、urlencoded 或 multipart 文本字段，name 必填；返回实际收到的内容 |
| `/lab/ws` | GET 升级 | 真实 WebSocket 文本回显，4 KiB 消息限制、20 秒心跳、连接最多 2 分钟 |
| `/lab/status/404`、`/lab/status/410` | GET/HEAD | 对应真实错误状态，附 X-Lab-Case |
| `/lab/redirect/{code}/{scope}/{target}` | GET/HEAD | `code` 可取 301/302/303/307/308。`ok` 指向 `/fixtures/redirects/{code}.html`，`internal` 返回相对地址，`external` 返回外链测试域名的完整地址。`missing` 指向固定错误接口 |

以上已知路径提供 OPTIONS；不支持的方法返回 405，未知路径返回 404。JSON 与表单请求体上限 16 KiB；只接收演示文本，不接收文件上传。`/lab/` 允许的来源为配置主站 IP、localhost/回环和全部配置域名对应的 HTTP 38080 和 HTTPS 38443 入口，未配置来源与 `Origin: null` 返回 403，不放宽协议或端口。公开静态演示资源允许无凭据跨域；媒体支持 Range，文件返回正确类型及 Content-Disposition。重定向不接受任意 URL。

协议依赖锁定为 `github.com/graphql-go/graphql v0.8.1`、`github.com/coder/websocket v1.8.15`，没有前端第三方运行依赖。媒体、照片与字体的来源、独立许可证见 [资源说明](frontend/fixtures/SOURCES.md)。

### 更新演示内容

生成的静态文件已保存在仓库，正常构建镜像无需 Python。修改分类内容时编辑生成器并重新运行；生成资源只用于本地测试站：

```bash
# 在 target_web/ 中执行
python3 scripts/generate-link-pages.py
go run scripts/generate-fixtures.go
CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -trimpath -ldflags='-s -w' \
  -o frontend/fixtures/downloads/sample.exe scripts/sample-download/main.go
./build.sh --frontend-only
TARGET_WEB_IMAGE_TAG="$(./build.sh --print-tag)" docker compose up -d --no-build --no-deps --wait frontend
```

## HTTPS 证书

自签名证书使用 ECDSA P-256 显式命名曲线，有效期 825 天。SAN 包含指定宿主机 IPv4、`localhost`、`127.0.0.1`、主域名 `TARGET_WEB_MAIN_HOST` 和外链测试域名 `TARGET_WEB_LINKS_HOST`。证书用途为 `CA:FALSE`、`digitalSignature`、`serverAuth`。

证书文件为 `certs/fullchain.pem` 和 `certs/privkey.pem`。私钥权限 600，仅只读挂载到前端容器 `/etc/nginx/certs`，不进入任一镜像。每次 `up` 检查证书与私钥是否齐全、配对，剩余有效期是否超过 30 天，以及证书是否覆盖当前 IP、回环地址和两个域名。任一检查失败就重新签发。`up` 重建容器并由 Nginx 载入证书，`down` 保留证书。

自签名证书默认不受浏览器信任。使用 `--cacert` 可校验证书和访问地址：

```bash
curl --noproxy '*' --cacert certs/fullchain.pem https://192.168.5.10:38443/healthz
curl --noproxy '*' --cacert certs/fullchain.pem https://127.0.0.1:38443/healthz
```

健康响应示例：`{"status":"ok","service":"target_web","scheme":"https"}`。`scheme` 表示浏览器到 Nginx 使用的协议；后端依赖 Nginx 覆盖的 `X-Forwarded-Proto`，因此后端应保持不发布宿主机端口。

更换 IP 时执行 `up --host <新 IP>`；手动续签：

```bash
./target_web.sh cert --host 192.168.5.10
./target_web.sh up --host 192.168.5.10
```

## 管理与开发验证

```bash
./target_web.sh upgrade
./target_web.sh status
./target_web.sh logs
./target_web.sh down

# 修改单个服务后，独立重建；首次启动仍使用上面的启动脚本
./build.sh --frontend-only
TARGET_WEB_IMAGE_TAG="$(./build.sh --print-tag)" docker compose up -d --no-build --no-deps --wait frontend
./build.sh --backend-only
TARGET_WEB_IMAGE_TAG="$(./build.sh --print-tag)" docker compose up -d --no-build --no-deps --wait backend
```

仅运行本地 Go API（需 Go 1.26.x，无需证书、静态文件）：

```bash
cd backend
go run ./cmd/server -http-addr 127.0.0.1:8000
# 另一个终端访问 http://127.0.0.1:8000/api
```

本地后端不提供页面。完整前后端联调使用 Compose，静态文件修改后重建 `frontend`。

```bash
# target_web/backend 中
go test -race ./...
go vet ./...
go build ./...

# 仓库根目录中
python3 -m unittest discover -s target_web/tests -v
```

协议参考 [HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html)、[Go net/http](https://pkg.go.dev/net/http)；代理配置参考 [Nginx upstream](https://nginx.org/en/docs/http/ngx_http_upstream_module.html) 和 [Nginx proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)。
