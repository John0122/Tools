#!/usr/bin/env bash
#
# gen-cert.sh - HTTPS 自签名证书生成工具
# 支持:单域名 / 多域名 / 泛域名 / IP,可选先生成本地 CA 再签发
#
set -euo pipefail

# ======================== 默认值(均可通过参数覆盖) ========================
DOMAINS=()
IPS=()
OUT_DIR="./certs"
NAME=""
DAYS=365
KEY_TYPE="rsa"          # rsa | ecdsa
KEY_SIZE=2048           # RSA 位数
CURVE="prime256v1"      # ECDSA 曲线
COUNTRY="CN"
STATE="Hunan"
LOCALITY="Changsha"
ORG="Self-Signed"
ORG_UNIT="IT"
EMAIL="pengzhuo0122@gmail.com"
CN=""
USE_CA=0
CA_DAYS=3650
PFX_PASS=""
FORCE=0
AUTO_BASE=1             # 泛域名时自动附带根域名

# ============================== 帮助信息 ==============================
usage() {
  cat <<EOF
用法: $(basename "$0") [选项] [域名...]

域名:
  -d, --domain DOMAIN    域名,可重复或用逗号分隔;支持泛域名(*.example.com)
                         也可直接作为位置参数传入;IP 会自动识别并放入 IP SAN
  -i, --ip IP            额外的 IP 地址,可重复或用逗号分隔
      --no-auto-base     泛域名时不自动附带根域名(默认会附带 example.com)

输出:
  -o, --output DIR       输出目录                      (默认: ${OUT_DIR})
  -n, --name NAME        文件名前缀                    (默认: 第一个域名,* 替换为 wildcard)
  -f, --force            覆盖已存在的文件
  -P, --pfx-pass PASS    同时导出 .pfx(PKCS#12),指定导出密码

证书参数:
      --days N           有效天数                      (默认: ${DAYS})
  -t, --key-type TYPE    密钥类型 rsa|ecdsa            (默认: ${KEY_TYPE})
  -b, --key-size BITS    RSA 密钥位数                  (默认: ${KEY_SIZE})
      --curve CURVE      ECDSA 曲线                    (默认: ${CURVE})
      --cn NAME          证书 CN                       (默认: 第一个域名)
  -C, --country CODE     国家(2 位)                   (默认: ${COUNTRY})
  -S, --state STATE      省/州                         (默认: ${STATE})
  -L, --locality CITY    城市                          (默认: ${LOCALITY})
  -O, --org ORG          组织                          (默认: ${ORG})
  -U, --org-unit UNIT    部门                          (默认: ${ORG_UNIT})
  -E, --email EMAIL      邮箱                          (默认: ${EMAIL})

CA 模式:
      --ca               先生成本地根 CA,再用它签发服务器证书
                         (客户端只需信任一次 ca.crt,之后签发的证书都可信)
      --ca-days N        CA 有效天数                   (默认: ${CA_DAYS})

  -h, --help             显示帮助

示例:
  $(basename "$0")                                   # localhost + 127.0.0.1
  $(basename "$0") -d example.com                    # 单域名
  $(basename "$0") -d example.com,www.example.com -i 192.168.1.10   # 多域名 + IP
  $(basename "$0") -d '*.example.com'                # 泛域名(同时包含 example.com)
  $(basename "$0") -d '*.example.com' -d '*.api.example.com' -d example.com
  $(basename "$0") --ca -d dev.local --days 825 -o ./out -O "My Corp" -C US
  $(basename "$0") -t ecdsa -d example.com -P changeit   # ECDSA + 导出 pfx
EOF
}

die()  { echo "错误: $*" >&2; exit 1; }
info() { echo "==> $*"; }

# 解析参数时取值(缺值则报错)
need_val() { [[ $# -ge 2 && -n "${2-}" ]] || die "选项 $1 需要一个值"; }

# 逗号分隔追加到数组(通过 nameref 之外的方式,兼容 bash 3.2)
add_items() {
  local kind="$1" val="$2" item
  local IFS=','
  for item in $val; do
    item="${item// /}"
    [[ -z "$item" ]] && continue
    if [[ "$kind" == "ip" ]]; then IPS+=("$item"); else DOMAINS+=("$item"); fi
  done
}

is_ip() {
  [[ "$1" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || [[ "$1" == *:* ]]
}

# ============================== 参数解析 ==============================
while [[ $# -gt 0 ]]; do
  case "$1" in
    -d|--domain)    need_val "$@"; add_items domain "$2"; shift 2 ;;
    -i|--ip)        need_val "$@"; add_items ip "$2"; shift 2 ;;
    --no-auto-base) AUTO_BASE=0; shift ;;
    -o|--output)    need_val "$@"; OUT_DIR="$2"; shift 2 ;;
    -n|--name)      need_val "$@"; NAME="$2"; shift 2 ;;
    -f|--force)     FORCE=1; shift ;;
    -P|--pfx-pass)  need_val "$@"; PFX_PASS="$2"; shift 2 ;;
    --days)         need_val "$@"; DAYS="$2"; shift 2 ;;
    -t|--key-type)  need_val "$@"; KEY_TYPE="$2"; shift 2 ;;
    -b|--key-size)  need_val "$@"; KEY_SIZE="$2"; shift 2 ;;
    --curve)        need_val "$@"; CURVE="$2"; shift 2 ;;
    --cn)           need_val "$@"; CN="$2"; shift 2 ;;
    -C|--country)   need_val "$@"; COUNTRY="$2"; shift 2 ;;
    -S|--state)     need_val "$@"; STATE="$2"; shift 2 ;;
    -L|--locality)  need_val "$@"; LOCALITY="$2"; shift 2 ;;
    -O|--org)       need_val "$@"; ORG="$2"; shift 2 ;;
    -U|--org-unit)  need_val "$@"; ORG_UNIT="$2"; shift 2 ;;
    -E|--email)     need_val "$@"; EMAIL="$2"; shift 2 ;;
    --ca)           USE_CA=1; shift ;;
    --ca-days)      need_val "$@"; CA_DAYS="$2"; shift 2 ;;
    -h|--help)      usage; exit 0 ;;
    -*)             die "未知选项: $1(使用 -h 查看帮助)" ;;
    *)              add_items domain "$1"; shift ;;
  esac
done

# ============================== 参数校验 ==============================
command -v openssl >/dev/null 2>&1 || die "未找到 openssl,请先安装"

[[ "$DAYS" =~ ^[0-9]+$ && "$DAYS" -gt 0 ]]       || die "--days 必须是正整数"
[[ "$CA_DAYS" =~ ^[0-9]+$ && "$CA_DAYS" -gt 0 ]] || die "--ca-days 必须是正整数"
[[ "$KEY_TYPE" == "rsa" || "$KEY_TYPE" == "ecdsa" ]] || die "--key-type 只能是 rsa 或 ecdsa"
[[ "$KEY_SIZE" =~ ^[0-9]+$ && "$KEY_SIZE" -ge 2048 ]] || die "RSA 密钥位数至少 2048"
[[ "$COUNTRY" =~ ^[A-Za-z]{2}$ ]] || die "国家代码必须是 2 位字母(如 CN、US)"
COUNTRY="$(echo "$COUNTRY" | tr '[:lower:]' '[:upper:]')"

# 没有指定任何域名/IP 时,默认 localhost
if [[ ${#DOMAINS[@]} -eq 0 && ${#IPS[@]} -eq 0 ]]; then
  DOMAINS=("localhost")
  IPS=("127.0.0.1" "::1")
  info "未指定域名,使用默认值: localhost, 127.0.0.1, ::1"
fi

# 把 -d 里混入的 IP 分流到 IP 列表,并校验域名格式
DNS_LIST=()
for d in ${DOMAINS[@]+"${DOMAINS[@]}"}; do
  if is_ip "$d"; then
    IPS+=("$d")
  else
    [[ "$d" =~ ^(\*\.)?[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)*$ ]] \
      || die "域名格式不合法: $d"
    [[ "$d" == *"*"* && "$d" != \*.* ]] && die "泛域名只能以 *. 开头: $d"
    DNS_LIST+=("$d")
  fi
done

# 泛域名自动附带根域名(*.example.com 不匹配 example.com 本身)
if [[ $AUTO_BASE -eq 1 ]]; then
  for d in ${DNS_LIST[@]+"${DNS_LIST[@]}"}; do
    if [[ "$d" == \*.* ]]; then
      DNS_LIST+=("${d#\*.}")
    fi
  done
fi

# 去重(保持顺序)
dedup() {
  local seen=" " out=() x
  for x in "$@"; do
    [[ "$seen" == *" $x "* ]] && continue
    seen+="$x "; out+=("$x")
  done
  printf '%s\n' "${out[@]}"
}
DNS_UNIQ=(); while IFS= read -r l; do [[ -n "$l" ]] && DNS_UNIQ+=("$l"); done < <(dedup ${DNS_LIST[@]+"${DNS_LIST[@]}"})
IP_UNIQ=();  while IFS= read -r l; do [[ -n "$l" ]] && IP_UNIQ+=("$l");  done < <(dedup ${IPS[@]+"${IPS[@]}"})

# CN 与文件名默认值
if [[ -z "$CN" ]]; then
  if   [[ ${#DNS_UNIQ[@]} -gt 0 ]]; then CN="${DNS_UNIQ[0]}"
  else CN="${IP_UNIQ[0]}"; fi
fi
if [[ -z "$NAME" ]]; then
  NAME="${CN//\*/wildcard}"
  NAME="${NAME//[^A-Za-z0-9._-]/_}"
fi
[[ ${#CN} -le 64 ]] || die "CN 长度不能超过 64 个字符,请用 --cn 指定较短的名称"

# 输出文件路径
mkdir -p "$OUT_DIR"
KEY_FILE="$OUT_DIR/$NAME.key"
CRT_FILE="$OUT_DIR/$NAME.crt"
CSR_FILE="$OUT_DIR/$NAME.csr"
CHAIN_FILE="$OUT_DIR/$NAME.fullchain.crt"
PFX_FILE="$OUT_DIR/$NAME.pfx"
CA_DIR="$OUT_DIR/ca"
CA_KEY="$CA_DIR/ca.key"
CA_CRT="$CA_DIR/ca.crt"

if [[ $FORCE -eq 0 ]]; then
  for f in "$KEY_FILE" "$CRT_FILE"; do
    [[ ! -e "$f" ]] || die "文件已存在: $f(使用 -f 覆盖)"
  done
fi

# ============================== 辅助函数 ==============================
gen_key() {  # $1 = 输出路径
  if [[ "$KEY_TYPE" == "rsa" ]]; then
    openssl genpkey -algorithm RSA -pkeyopt "rsa_keygen_bits:${KEY_SIZE}" -out "$1" 2>/dev/null
  else
    openssl genpkey -algorithm EC -pkeyopt "ec_paramgen_curve:${CURVE}" \
      -pkeyopt ec_param_enc:named_curve -out "$1" 2>/dev/null
  fi
  chmod 600 "$1"
}

# DN 段(为空的字段不写入)
write_dn() {
  {
    echo "[dn]"
    echo "C = $COUNTRY"
    [[ -n "$STATE"    ]] && echo "ST = $STATE"
    [[ -n "$LOCALITY" ]] && echo "L = $LOCALITY"
    [[ -n "$ORG"      ]] && echo "O = $ORG"
    [[ -n "$ORG_UNIT" ]] && echo "OU = $ORG_UNIT"
    [[ -n "$EMAIL"    ]] && echo "emailAddress = $EMAIL"
    echo "CN = $CN"
  }
}

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
CFG="$TMP_DIR/openssl.cnf"

# 生成服务器证书的 openssl 配置
{
  echo "[req]"
  echo "default_md = sha256"
  echo "prompt = no"
  echo "distinguished_name = dn"
  echo "x509_extensions = v3_ext"
  echo "req_extensions = v3_ext"
  echo
  write_dn
  echo
  echo "[v3_ext]"
  echo "basicConstraints = CA:FALSE"
  if [[ "$KEY_TYPE" == "rsa" ]]; then
    echo "keyUsage = critical, digitalSignature, keyEncipherment"
  else
    echo "keyUsage = critical, digitalSignature"
  fi
  echo "extendedKeyUsage = serverAuth, clientAuth"
  echo "subjectKeyIdentifier = hash"
  echo "subjectAltName = @alt_names"
  echo
  echo "[alt_names]"
  i=1; for d in ${DNS_UNIQ[@]+"${DNS_UNIQ[@]}"}; do echo "DNS.$i = $d"; i=$((i+1)); done
  i=1; for p in ${IP_UNIQ[@]+"${IP_UNIQ[@]}"};   do echo "IP.$i = $p";  i=$((i+1)); done
} > "$CFG"

# ============================== 生成证书 ==============================
info "生成服务器私钥 ($KEY_TYPE)"
gen_key "$KEY_FILE"

if [[ $USE_CA -eq 1 ]]; then
  # ---- CA 模式:生成/复用根 CA,再签发 ----
  mkdir -p "$CA_DIR"
  if [[ -f "$CA_KEY" && -f "$CA_CRT" ]]; then
    info "复用已有 CA: $CA_CRT"
  else
    info "生成本地根 CA"
    CA_CFG="$TMP_DIR/ca.cnf"
    {
      echo "[req]"
      echo "prompt = no"
      echo "distinguished_name = ca_dn"
      echo "x509_extensions = v3_ca"
      echo "[ca_dn]"
      echo "C = $COUNTRY"
      [[ -n "$STATE"    ]] && echo "ST = $STATE"
      [[ -n "$LOCALITY" ]] && echo "L = $LOCALITY"
      [[ -n "$ORG"      ]] && echo "O = $ORG"
      echo "CN = ${ORG:-Self-Signed} Root CA"
      echo "[v3_ca]"
      echo "basicConstraints = critical, CA:TRUE"
      echo "keyUsage = critical, keyCertSign, cRLSign"
      echo "subjectKeyIdentifier = hash"
    } > "$CA_CFG"
    gen_key "$CA_KEY"
    openssl req -new -x509 -sha256 -key "$CA_KEY" -days "$CA_DAYS" \
      -config "$CA_CFG" -out "$CA_CRT"
  fi

  info "生成 CSR 并由 CA 签发"
  openssl req -new -sha256 -key "$KEY_FILE" -config "$CFG" -out "$CSR_FILE"
  # 签发阶段的扩展文件:在服务器扩展基础上追加 authorityKeyIdentifier
  EXT_CFG="$TMP_DIR/sign.cnf"
  sed 's/^subjectKeyIdentifier = hash$/subjectKeyIdentifier = hash\
authorityKeyIdentifier = keyid,issuer/' "$CFG" > "$EXT_CFG"
  openssl x509 -req -sha256 -in "$CSR_FILE" -CA "$CA_CRT" -CAkey "$CA_KEY" \
    -CAcreateserial -CAserial "$CA_DIR/ca.srl" -days "$DAYS" \
    -extfile "$EXT_CFG" -extensions v3_ext -out "$CRT_FILE" 2>/dev/null
  cat "$CRT_FILE" "$CA_CRT" > "$CHAIN_FILE"
  rm -f "$CSR_FILE"
else
  # ---- 自签名模式 ----
  info "生成自签名证书"
  openssl req -new -x509 -sha256 -key "$KEY_FILE" -days "$DAYS" \
    -config "$CFG" -extensions v3_ext -out "$CRT_FILE"
fi

# 可选:导出 PFX
if [[ -n "$PFX_PASS" ]]; then
  info "导出 PFX"
  PFX_ARGS=(-export -inkey "$KEY_FILE" -in "$CRT_FILE" -out "$PFX_FILE" -passout "pass:$PFX_PASS")
  [[ $USE_CA -eq 1 ]] && PFX_ARGS+=(-certfile "$CA_CRT")
  openssl pkcs12 "${PFX_ARGS[@]}"
  chmod 600 "$PFX_FILE"
fi

# ============================== 结果输出 ==============================
echo
info "完成!证书信息:"
openssl x509 -in "$CRT_FILE" -noout -subject -issuer -dates
echo "SAN:"
openssl x509 -in "$CRT_FILE" -noout -text | grep -A1 "Subject Alternative Name" | tail -n1 | sed 's/^ */  /'
echo
echo "生成的文件:"
echo "  私钥:     $KEY_FILE"
echo "  证书:     $CRT_FILE"
[[ $USE_CA -eq 1 ]]     && echo "  证书链:   $CHAIN_FILE" && echo "  根 CA:    $CA_CRT   <- 需要导入到客户端/浏览器的受信任根证书"
[[ -n "$PFX_PASS" ]]    && echo "  PFX:      $PFX_FILE"
echo
echo "Nginx 示例:"
echo "  ssl_certificate     $([[ $USE_CA -eq 1 ]] && echo "$CHAIN_FILE" || echo "$CRT_FILE");"
echo "  ssl_certificate_key $KEY_FILE;"
