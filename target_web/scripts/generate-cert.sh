#!/usr/bin/env bash
# 参考 FutureConsole/deploy/lib/cert.sh，在宿主机生成带访问 IP 的自签名证书。
set -euo pipefail

die() { printf '错误：%s\n' "$*" >&2; exit 1; }

if [[ $# -lt 2 || $# -gt 3 || ( $# -eq 3 && "$3" != --force ) ]]; then
  die "用法：$0 <宿主机 IPv4> <证书目录> [--force]"
fi
host=$1
cert_dir=$2
force=${3:-}
# 直接签发、源码启动及离线部署共用主域名与外链测试域名的默认值和校验规则。
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
. "$ROOT/frontend/docker-entrypoint.d/site-domains.sh"
configure_site_domains

# 写入 SAN 前按页面使用的规则校验宿主机 IPv4。
printf '%s\n' "$host" | LC_ALL=C awk -f "$ROOT/frontend/docker-entrypoint.d/ip-origin.awk" || die "不是有效的 IPv4 地址：$host"
command -v openssl >/dev/null 2>&1 || die "需要 OpenSSL 1.1.1 或更新版本"
[[ -n "$cert_dir" ]] || die "证书目录不能为空"
umask 077
mkdir -p -- "$cert_dir"
cert_dir=$(cd -- "$cert_dir" && pwd)
cert="$cert_dir/fullchain.pem"
key="$cert_dir/privkey.pem"

# 复用前同时验证有效期、访问地址、回环地址及密钥配对，避免 Web 服务启动失败。
reusable_cert() {
  local cert_pub key_pub domain
  [[ -s "$cert" && -s "$key" ]] || return 1
  openssl x509 -in "$cert" -noout -checkend 2592000 >/dev/null 2>&1 || return 1
  openssl verify -CAfile "$cert" -purpose sslserver -verify_ip "$host" "$cert" >/dev/null 2>&1 || return 1
  openssl verify -CAfile "$cert" -verify_ip 127.0.0.1 "$cert" >/dev/null 2>&1 || return 1
  openssl verify -CAfile "$cert" -verify_hostname localhost "$cert" >/dev/null 2>&1 || return 1
  # 主域名或外链测试域名变更时，旧证书须同时覆盖两者才能复用。
  for domain in "$TARGET_WEB_MAIN_HOST" "$TARGET_WEB_LINKS_HOST"; do
    openssl verify -CAfile "$cert" -verify_hostname "$domain" "$cert" >/dev/null 2>&1 || return 1
  done
  cert_pub=$(openssl x509 -in "$cert" -noout -pubkey 2>/dev/null) || return 1
  key_pub=$(openssl pkey -in "$key" -passin pass: -pubout 2>/dev/null) || return 1
  [[ "$cert_pub" == "$key_pub" ]]
}

if [[ "$force" != --force ]] && reusable_cert; then
  chmod 600 "$key"
  printf '复用 HTTPS 证书：%s\n' "$cert"
  exit 0
fi

san="IP:$host,DNS:localhost,DNS:$TARGET_WEB_MAIN_HOST,DNS:$TARGET_WEB_LINKS_HOST"
[[ "$host" == 127.0.0.1 ]] || san="$san,IP:127.0.0.1"
temporary=$(mktemp -d "$cert_dir/.generate.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT

# 与 FutureConsole 一致：P-256、显式命名曲线、825 天、仅用于服务器签名。
# 先完整生成到临时目录；OpenSSL 失败时保留原证书和私钥。
openssl req -x509 -newkey ec \
  -pkeyopt ec_paramgen_curve:prime256v1 -pkeyopt ec_param_enc:named_curve \
  -nodes -days 825 -subj "/CN=$host" \
  -addext "subjectAltName=$san" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature" \
  -addext "extendedKeyUsage=serverAuth" \
  -keyout "$temporary/privkey.pem" -out "$temporary/fullchain.pem" \
  || die "生成证书失败，请检查 OpenSSL 版本及目录权限"
chmod 600 "$temporary/privkey.pem"
chmod 644 "$temporary/fullchain.pem"
mv -f -- "$temporary/privkey.pem" "$key"
mv -f -- "$temporary/fullchain.pem" "$cert"
printf '已生成 HTTPS 证书（825 天，SAN：%s）\n' "$san"
