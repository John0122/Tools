# 参考 FutureConsole：仅复制已整理的静态产物和 Nginx 配置，无 RUN，不需要跨架构模拟器。
# 构建上下文由 ../build.sh 临时生成，原生 HTML/JS/CSS 无需 Node.js 编译。
FROM nginx:1.31-alpine-slim
# build.sh 将本次镜像标签写入 OCI 版本字段。
ARG VERSION
ARG COMMIT=
# OCI 标题与构建使用的镜像名称一致。
LABEL org.opencontainers.image.title="tools-target-web-frontend" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${COMMIT}"
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY nginx/proxy-api.conf /etc/nginx/proxy-api.conf
COPY nginx/lab-locations.conf /etc/nginx/lab-locations.conf
COPY nginx/external.conf.template /etc/nginx/external.conf.template
COPY --chmod=755 entrypoint/25-link-lab.sh /docker-entrypoint.d/25-link-lab.sh
# IP 与域名校验器只在启动时读取，不放入静态公开目录。
COPY entrypoint/ip-origin.awk /docker-entrypoint.d/ip-origin.awk
COPY entrypoint/site-domains.sh /etc/nginx/site-domains.sh
# 轮次快照在启动时选用，域名占位符随后与正常页面一起替换。
COPY entrypoint/monitor-round.sh /etc/nginx/monitor-round.sh
COPY monitoring-round-2/ /etc/nginx/monitoring-round-2/
COPY html/ /usr/share/nginx/html/
EXPOSE 8080 8443
