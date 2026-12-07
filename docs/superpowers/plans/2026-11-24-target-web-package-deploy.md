# Target Web 打包与部署实施计划

> 使用 `superpowers:executing-plans` 在当前会话实施；权限以仓库规范和本次用户指示为准。

**目标：** 恢复 `38080:8080`，保留 `38443:8443`，提供双镜像离线打包与目标机器部署入口。

**结构**　`package.sh` 复用 `build.sh`，导出同标签、同 Linux 架构的两个镜像及必要运行文件。`deploy.sh` 校验离线包和目标架构，导入镜像后复用 `target_web.sh up --no-build`。部署主机自动检测 IPv4 或使用 `--host` 指定的地址，用于签发证书和生成内网 IP 外链。

**技术：** Bash 3.2、Docker/Compose、tar、SHA-256、现有 OpenSSL/AWK；无新增依赖。

**依据：** 本次恢复端口与新增脚本指示、`target_web/README.md` 和外链检测设计。

## 约束

- 构建、离线导出和部署校验使用 `tools-target-web-frontend:<标签>` 和 `tools-target-web-backend:<标签>`。Compose 项目 `tools-target-web` 下的容器名固定为 `tools-target-web-frontend` 和 `tools-target-web-backend`。Go 的 8000 端口仅在容器网络内监听。
- `target_web/VERSION` 提供默认发布版本。构建和打包优先使用 `--version`，其次使用 `TARGET_WEB_IMAGE_TAG`，也支持 `--arch amd64|arm64`。离线部署使用包内 `bundle.env` 记录的实际标签。
- 默认输出 `target_web/dist/target-web-<标签>-linux-<架构>.tar.gz`；已有同名包拒绝覆盖。
- 白名单打包运行文件，不包含源码、开发缓存、现有证书和私钥。
- 打包脚本支持 `--no-build` 导出已有镜像；部署无需 Go，不联网拉取业务镜像，不修改 hosts、代理或证书信任。
- 在新包目录运行 `target_web.sh upgrade` 时，`deploy.sh` 先校验完整性和平台，再从当前 Compose 项目读取部署地址，导入镜像并核对 ID，最后通过 `up --no-build` 切换容器并等待健康。包内校验清单包含读取部署地址的脚本。
- 检查范围为基础语法、格式、静态检查和 Go 编译；单元测试、实际打包、镜像构建和服务验证需另行授权，提交与推送按用户明确指示执行。

## 审查重点

- 标签无效、镜像缺失或两个镜像平台不一致：打包在导出前失败。
- 包损坏、元数据缺失、目标机器架构不匹配：部署在导入和重建服务前失败。
- 导入后标签对应的镜像 ID 不符合包内记录：不启动服务。
- 路径包含空格、命令失败或收到中断：保留原有包，仅清理本次临时目录。
- HTTP 来源恢复后仍精确限制端口；HTTPS 页面禁止连接明文 WS。

## 任务

- [x] 恢复 Compose HTTP 映射、首页 HTTP 导航、IP HTTP 样例、WS 按钮及后端 HTTP Origin；同步现有来源测试与页面生成产物。
- [x] 新增 `package.sh`：解析构建参数、校验镜像平台与 ID、白名单复制运行文件、生成元数据与 SHA-256、原子输出压缩包。
- [x] 新增 `deploy.sh`：校验完整性、严格读取元数据、验证 Docker 平台、导入并检查镜像、调用现有启动脚本；运行包内直接执行管理脚本时默认跳过构建。
- [x] 同步 README、目录规范及现有设计/计划中的端口、样例数量和离线部署说明。
- [x] 执行获准的基础检查并审查最终差异；说明未执行的运行验证。
