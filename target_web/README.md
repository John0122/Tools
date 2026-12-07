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
│   ├── links/                 # 二级目录、13 个三级分类页、样例清单
│   ├── fixtures/              # 真实演示资源与素材许可证
│   ├── docker-entrypoint.d/   # 校验并注入受控域名及 IP 入口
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

脚本检测宿主机默认路由 IPv4；未配置局域网入口时，在交互终端提示输入另一套 target_web 的局域网 IPv4，回车可跳过。随后生成或复用证书，通过 `build.sh` 在本机编译并构建两个镜像，等待两个容器健康后输出访问地址。`--host` 指定证书中的访问 IP，`--lan-ip` 指定另一台设备的测试链接 IP；端口发布到宿主机所有接口。地址检测与手动输入目前使用 IPv4。

**从旧分组迁移。** 如果 Docker Desktop 中的分组仍为 `target-web`，先在原部署目录执行以下命令，停止并移除旧项目的容器，释放固定容器名及端口。这会短暂中断服务，宿主机上的 `certs/` 目录会保留。

```bash
TARGET_WEB_IMAGE_TAG="${TARGET_WEB_IMAGE_TAG:-local}" docker compose -p target-web -f compose.yaml down --remove-orphans
```

然后在含新配置的目录启动 `tools-target-web`。源码部署执行 `./target_web.sh up`，本地已有对应版本的两个镜像时可用 `./target_web.sh up --no-build`。离线部署执行新包内的 `./deploy.sh`。沿用原来的宿主机 IP 和域名配置。若部署命令通过 `-p` 或 `COMPOSE_PROJECT_NAME` 显式指定项目名，也将它设为 `tools-target-web`。

直接使用 Compose 时，先准备镜像与证书：

```bash
export TARGET_WEB_HOST=192.168.5.10
export TARGET_WEB_EXTERNAL_HOSTS=www.pz-target-web.com,www.pz-target-web-1.com,www.pz-target-web-2.com
./build.sh
./target_web.sh cert --host "$TARGET_WEB_HOST"
TARGET_WEB_IMAGE_TAG="$(./build.sh --print-tag)" docker compose up -d --no-build --force-recreate --remove-orphans --wait
```

直接使用 Compose 时，上述环境变量须在同一终端保留，以便后端允许实际主站来源。通常使用 `target_web.sh up --host ...` 自动传入即可。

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

`package.sh` 在构建机器生成离线压缩包，`deploy.sh` 在目标机器解压目录执行。运行包包含前后端两个镜像、Compose 配置、管理脚本、证书生成脚本、IP 与域名列表校验器和本说明；不包含 Go/前端源码、开发工具链、缓存及已有证书或私钥。静态页面及演示资源已包含在前端镜像中。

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

# 多网卡或自动部署时，显式设置本站和另一套服务的局域网 IP
./deploy.sh --host 192.168.5.10 --lan-ip 192.168.5.20
```

部署先校验包内文件、元数据、目标架构及 Compose 配置，校验通过才导入镜像；导入后检查镜像 ID，随后调用 `target_web.sh up --no-build`。本站 IP 自动检测失败时使用 `--host`；未配置局域网链接时提示输入另一台设备的私有 IPv4，回车可跳过。证书在解压目录的 `certs/` 生成或复用，两个容器健康后输出 HTTP 38080 和 HTTPS 38443 入口。

部署镜像标签固定取包内元数据。包内直接执行 `target_web.sh up` 也会沿用该标签并跳过构建；首次部署仍须使用 `deploy.sh` 导入镜像。环境变量 `TARGET_WEB_EXTERNAL_HOSTS` 和 `TARGET_WEB_LAN_IP_ORIGIN` 的用法与源码启动一致；运行脚本不保存这些配置，后续部署需再次传入。部署不修改系统 DNS/hosts、代理或证书信任，域名解析按下文配置。

```bash
./target_web.sh status
./target_web.sh logs
./target_web.sh down
```

保留解压目录作为运行目录，运行期间不要移动或删除它，其中的证书目录通过只读挂载供前端使用。更新时可在新的包目录执行 `deploy.sh`，同一 Docker 上的 `tools-target-web` Compose 项目会重建为新镜像；新目录会生成自己的证书，因此 HTTPS 客户端可能需要重新信任。再次部署时应显式传入原有域名和局域网配置。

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

首页入口 → `/links/` 二级目录 → 13 个三级分类页。分类与 HTML 技术特征决定各页中的演示区域；不递归生成大量子页面。

三级页面的资源访问链接统一在新标签页打开，包括站内外普通链接、动态生成链接、暗链、死链、重定向入口及样例清单等资料链接，保留当前测试页面。文件链接由浏览器按下载响应处理。

| 三级路径（`/links/` 下） | 分类 | 实际样例 |
| --- | --- | --- |
| `navigation/` | 页面跳转 | a href、动态 DOM、canonical、Open Graph、Twitter Card |
| `javascript/` | JavaScript | script src、模块及依赖、动态加载、preload/prefetch/preconnect/dns-prefetch |
| `css/` | CSS | link stylesheet、@import、背景 url() |
| `images/` | 图片 | PNG/JPG/GIF/SVG/WebP、picture/source、srcset |
| `media/` | 音视频 | MP4、MP3、M3U8、source、外站播放器 |
| `api/` | API | Fetch GET、XHR POST、GraphQL 查询与变量、失效接口 |
| `websocket/` | WebSocket | WS / WSS 握手、文本回显、心跳、关闭 |
| `iframe/` | 嵌入页面 | 独立文档、地图示意、状态组件、失效 iframe |
| `downloads/` | 文件下载 | 有效 PDF/DOCX/ZIP/EXE 与附件响应头 |
| `fonts/` | 字体 | @font-face 加载 WOFF/WOFF2/TTF/OTF |
| `forms/` | 表单 | 原生 GET、POST urlencoded/multipart、formaction 覆盖 |
| `redirects/` | 重定向 | 301/302/303/307/308、Meta Refresh、JS 跳转、失效跳转链 |
| `ip-address/` | IP 地址链接 | 内站 HTTP/HTTPS、公网外站、局域网其他设备、内站 IP 暗链与 404/410 |

前 12 个分类页还包含站内暗链、站外暗链、站内 404、站外 410，以及正常折叠内容对照。IP 分类单独提供内站 IP 暗链和真实 404/410，不混入域名外站样例，也不预设公网或局域网服务的响应。暗链真实存在于 DOM，通过隐藏容器、透明或屏外定位隐藏；隐藏目标不在普通可见链接中重复出现。暗链表示可见性，死链表示可达性，站内/站外表示归属，这些维度分别记录。正常 script/link 资源声明不因为不可见就被当成暗链。

`/links/cases.json` 提供 144 条样例记录，包含固定编号、页面、技术特征、目标、方法、触发方式、可见性和预期 HTTP 状态，是结果核对清单；需要独立衡量发现能力时，不把清单作为扫描起点。IP 分类占 7 条，公网目标固定为 `https://1.1.1.1/cdn-cgi/trace`；局域网目标未配置时 `target` 为 null，页面显示未配置说明。IP 记录另含 `ip_group`，取值为 `internal`、`public`、`lan`；原有 `scope` 继续表示站点归属，公网和局域网其他设备都为 `external`。这两个目标的 `expected_status` 始终为 null，表示不预设响应状态。跳转记录的状态是第一跳，仍应跟踪最终目标。DNS 预取与预连接没有 HTTP 响应，其方法和状态字段为 null。资源提示和社交元数据不保证浏览器主动请求；动态按钮、表单和 WS/WSS 需要实际交互触发。

图片、字体、媒体和下载均为实际文件；`sample.exe` 是仅打印说明的 Windows 程序。M3U8 引用有效 MP3 Packed Audio 分片，播放需要原生支持 HLS 的浏览器。预置 404/410 会出现在浏览器网络面板和控制台中，这是正常测试数据。

### 多域名与受控外站配置

同一个前端服务支持多个域名，复用同一个容器、IP、HTTP 38080 与 HTTPS 38443 端口。任一配置域名都直接提供完整靶机首页、`/links/` 分类页、静态资源、同源 `/api`、`/lab/` 和 `/healthz`，保留浏览器访问时使用的域名；原有 `/fixtures/landing.html` 等演示地址继续可用。

通过 `TARGET_WEB_EXTERNAL_HOSTS` 设置逗号分隔的域名列表：

```bash
TARGET_WEB_EXTERNAL_HOSTS=www.pz-target-web.com,www.pz-target-web-1.com,www.pz-target-web-2.com \
  ./target_web.sh up --host 192.168.5.10

# 离线包使用相同配置
TARGET_WEB_EXTERNAL_HOSTS=www.pz-target-web.com,www.pz-target-web-1.com,www.pz-target-web-2.com \
  ./deploy.sh --host 192.168.5.10
```

域名统一使用 `TARGET_WEB_EXTERNAL_HOSTS` 配置，支持单个域名或逗号分隔的多个域名；列表未设置或为空时默认使用 `www.pz-target-web.com,www.pz-target-web-1.com,www.pz-target-web-2.com`。每一项须为合法的小写 DNS 名称，不填协议、端口、路径、通配符或 IP；允许逗号两侧的空格和制表符，重复域名保留首次出现的位置，空项、连续/末尾逗号及换行会被拒绝。非法列表不会回退到默认域名。

第一个域名作为外链演示资源和固定站外重定向的目标，所有域名共享同一份页面与样例清单。各域名都纳入证书 SAN，以及后端 CORS/WebSocket 的来源白名单。每个浏览器或扫描器所在设备都需配置所有域名的 DNS/hosts，例如部署 IP 为 `192.168.5.10` 时：

```text
192.168.5.10 www.pz-target-web.com www.pz-target-web-1.com www.pz-target-web-2.com
```

部署脚本不修改系统 hosts 或证书信任。自签名证书同时覆盖主站 IP 和全部配置域名，浏览器需要允许或信任相应入口使用的证书，HTTPS 子资源才能加载。可分别访问 `https://www.pz-target-web.com:38443/` 、`https://www.pz-target-web-1.com:38443/` 和 `https://www.pz-target-web-2.com:38443/` 检查首页。页面引用第一个域名的 HTTPS 样例资源；HTTP 页面可测试 WS 38080 和 WSS 38443，HTTPS 页面只启用 WSS，避免混合内容阻止连接。

外链清单的站内/站外标记以 IP 入口为对照：从 IP 访问时，第一个域名用于站外测试；从该域名访问时，相同域名的资源属于站内；从其他配置域名访问时，指向第一个域名的资源仍属于跨来源请求。需要核对清单中的站外样例时，从 `https://<靶机IP>:38443/links/` 开始扫描。所有入口都保留真实 404/410，不将缺失资源回退到首页。

使用系统或浏览器代理时，将部署 IP 和外站域名加入直连列表；hosts 映射不能保证代理服务器也能解析该域名。命令行示例使用 `--noproxy '*'` 直接访问本地靶机。

只使用一个域名时，直接填写一个名称：

```bash
TARGET_WEB_EXTERNAL_HOSTS=resources.lab.test ./target_web.sh up --host 192.168.5.10
```

域名配置变化后，使用相同环境变量重新执行 `up`（离线包也可重新执行 `deploy.sh`），更新证书检查、前端运行产物与后端允许来源；也需同步各访问设备的解析设置。运行脚本不保存域名列表，后续部署需再次传入。`TARGET_WEB_HOST` 由 `up --host` 或 IP 自动检测传入前端 IP 样例及后端来源配置。无需改 hosts 的命令行检查：

```bash
curl --noproxy '*' --cacert certs/fullchain.pem \
  --resolve www.pz-target-web.com:38443:192.168.5.10 \
  https://www.pz-target-web.com:38443/fixtures/landing.html
```

### IP 地址链接配置

`/links/ip-address/` 仅使用 URL 中直接写出的 IPv4 地址，分组规则如下：

| 分组 | 地址来源 | 约束 |
| --- | --- | --- |
| 内站 | `TARGET_WEB_HOST`，由启动脚本检测或 `--host` 指定 | 本站 IP 优先归内站，即使它使用私有地址；提供 HTTP 38080 和 HTTPS 38443 样例 |
| 外站（公网） | 固定为 `https://1.1.1.1/cdn-cgi/trace` | 通过公网 IPv4 访问诊断文本，保留完整路径 |
| 局域网 | 部署时输入 IP，或使用 `--lan-ip` / `TARGET_WEB_LAN_IP_ORIGIN` | 另一套服务所在设备的 RFC 1918 私有 IPv4，不能重复本站 IP |

公网链接直接写入 HTML 与 `cases.json`，无需配置，不再读取 `TARGET_WEB_PUBLIC_IP_ORIGIN`。页面保留实际目标地址，点击后在新标签页打开，不自动请求或预设响应状态。

在另一台局域网设备部署相同服务后，运行 `./target_web.sh up`，在提示中输入该设备的 IP：

```text
请输入另一套 target_web 的局域网 IPv4（例如 192.168.5.20，回车跳过）：192.168.5.20
局域网测试链接：https://192.168.5.20:38443/
```

输入只接受裸 IPv4，不带协议、端口或路径；局域网范围为 `10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`，不能与 `TARGET_WEB_HOST` 相同。非法输入会重新提示；回车跳过，输入流中断则取消部署。输入不会保存到配置文件，下一次部署重新输入，适合设备 IP 变化的场景。HTTPS 使用另一套服务自己的证书与 38443 端口。

自动部署或需要直接指定时，使用仅适用于 `up` 的 `--lan-ip`：

```bash
./target_web.sh up --host 192.168.5.10 --lan-ip 192.168.5.20
```

也可沿用 `TARGET_WEB_LAN_IP_ORIGIN` 指定 HTTP 或其他端口，例如：

```bash
TARGET_WEB_LAN_IP_ORIGIN=https://192.168.5.20:38443 \
  ./target_web.sh up --host 192.168.5.10
```

入口环境变量接受 `http(s)://IPv4[:端口]` 和可选末尾 `/`，不接受域名、IPv6、认证信息、路径、查询参数或片段；端口范围为 1–65535，不使用前导零。`--lan-ip` 优先于入口环境变量；已有显式配置时不再提示。无交互终端且未配置时直接跳过，不等待输入；页面显示说明，清单保留记录但目标为 null，不生成空链接。启动脚本在生成证书和构建前校验配置，容器入口再次校验；直接运行 Compose 时由容器拒绝错误配置。局域网链接访问目标根路径并在新标签页打开，不自动探测设备。

启动时将本站 IP 和局域网入口写入 HTML 与 `cases.json`，无需执行 JavaScript 即可发现链接。设备地址变化后重新执行 `up` 并输入新 IP，或通过参数/环境变量传入；已构建新版本镜像时可添加 `--no-build`。直接运行 Compose 没有交互提示，须提供 `TARGET_WEB_HOST` 和需要的 `TARGET_WEB_LAN_IP_ORIGIN`；本站地址省略时默认为 `127.0.0.1`，只适用于同机访问。IP 配置不替代其他分类使用的 `TARGET_WEB_EXTERNAL_HOSTS` 域名列表。

### 后端样例契约

| 接口 | 方法 | 行为 |
| --- | --- | --- |
| `/lab/rest` | GET/HEAD/POST | 查询或 JSON 中的 name/message 原样返回，不保存 |
| `/lab/graphql` | POST JSON | Query service、article(id: ID!)、echo(message: String!)；有效 article ID 为 intro，未知 ID 为 null；无效查询返回 400 |
| `/lab/form` | GET/HEAD/POST | GET、urlencoded 或 multipart 文本字段，name 必填；返回实际收到的内容 |
| `/lab/ws` | GET 升级 | 真实 WebSocket 文本回显，4 KiB 消息限制、20 秒心跳、连接最多 2 分钟 |
| `/lab/status/404`、`/lab/status/410` | GET/HEAD | 对应真实错误状态，附 X-Lab-Case |
| `/lab/redirect/{code}/{scope}/{target}` | GET/HEAD | code 为 301/302/303/307/308，scope 为 internal/external，target 为 ok/missing；只跳转到固定演示目标 |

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

生成方式参考 `FutureConsole/deploy/lib/cert.sh` 的 `gen_self_signed`：ECDSA P-256 显式命名曲线、有效期 825 天；SAN 包含指定宿主机 IPv4、`localhost`、`127.0.0.1` 和 `TARGET_WEB_EXTERNAL_HOSTS` 中的全部域名（列表未设置或为空时使用默认域名）；设置 `CA:FALSE`、`digitalSignature`、`serverAuth`。

证书文件为 `certs/fullchain.pem` 和 `certs/privkey.pem`。私钥权限 600，仅只读挂载到前端容器 `/etc/nginx/certs`，不进入任一镜像。Nginx 在启动时加载并校验证书。每次 `up` 检查证书，缺失、损坏、密钥不配对、IP 或任一配置域名不匹配、有效期不足 30 天时重新生成；否则复用。增加域名后如旧证书未覆盖该域名，将自动重签。`up` 重建容器以载入证书，`down` 保留证书。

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
