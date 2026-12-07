#!/bin/sh
# 启动时生成站点配置；支持复用镜像在不同测试域名和 IP 下部署。
set -eu
# 先校验主域与外链测试域，再写入虚拟主机和页面。
. /etc/nginx/site-domains.sh
configure_site_domains
main_ip=${TARGET_WEB_HOST:-127.0.0.1}

# 仅替换宿主机地址，先校验 IPv4 以便安全写入页面和清单。
printf '%s\n' "$main_ip" | LC_ALL=C awk -f /docker-entrypoint.d/ip-origin.awk || { echo '宿主机 IPv4 地址格式错误' >&2; exit 1; }
# 所有访问者共用本轮快照；先选择文件，再给选中的页面和清单填入部署地址。
sh /etc/nginx/monitor-round.sh /etc/nginx/monitoring-round-2 /usr/share/nginx/html
# 两个域名共用现有路由，外链资源及清单中的目标统一使用外链测试域名。
sed -e "s/__LAB_MAIN_HOST__/$TARGET_WEB_MAIN_HOST/g" \
    -e "s/__LAB_EXTERNAL_HOST__/$TARGET_WEB_LINKS_HOST/g" \
    /etc/nginx/external.conf.template > /etc/nginx/conf.d/external.conf
# 只处理明确的文本产物目录，二进制资源不参与替换。
find /usr/share/nginx/html/links /usr/share/nginx/html/fixtures /usr/share/nginx/html/js \
  -type f \( -name '*.html' -o -name '*.css' -o -name '*.js' -o -name '*.json' \) \
  -exec sed -i \
    -e "s|__LAB_MAIN_HOST__|$TARGET_WEB_MAIN_HOST|g" \
    -e "s|__LAB_EXTERNAL_HOST__|$TARGET_WEB_LINKS_HOST|g" \
    -e "s|__LAB_INTERNAL_HOST__|$main_ip|g" {} +
