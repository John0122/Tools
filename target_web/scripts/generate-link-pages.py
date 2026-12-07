#!/usr/bin/env python3
"""生成可静态提取的固定演示页面与样例清单；不在浏览器中模拟网络结果。"""

from collections import Counter
from functools import partial
from html import escape as esc
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "frontend"
# 所有生成页面沿用首页的内嵌图标，避免新增图标请求干扰外链检测样例。
FAVICON = '<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20width=%2224%22%20height=%2224%22%20viewBox=%220%200%2024%2024%22%20fill=%22none%22%20stroke=%22%230d8e91%22%20stroke-width=%222%22%20stroke-linecap=%22round%22%20stroke-linejoin=%22round%22%20class=%22icon%20icon-tabler%20icons-tabler-outline%20icon-tabler-brand-feedly%22%3E%3Cpath%20stroke=%22none%22%20d=%22M0%200h24v24H0z%22%20fill=%22none%22%20/%3E%3Cpath%20d=%22M7.833%2012.278l4.445%20-4.445%22%20/%3E%3Cpath%20d=%22M10.055%2014.5l2.223%20-2.222%22%20/%3E%3Cpath%20d=%22M12.278%2016.722l.555%20-.555%22%20/%3E%3Cpath%20d=%22M19.828%2014.828a4%204%200%200%200%200%20-5.656l-5%20-5a4%204%200%200%200%20-5.656%200l-5%205a4%204%200%200%200%200%205.656l6.171%206.172h3.314l6.171%20-6.172%22%20/%3E%3C/svg%3E">'
# 主域名标明样例清单的访问入口，受控站外资源统一指向外链测试域名。
MAIN_ORIGIN = "https://__LAB_MAIN_HOST__:38443"
EXT = "https://__LAB_EXTERNAL_HOST__:38443"
# 公网诊断地址固定，内网样例的宿主机 IPv4 在部署时填入。
PUBLIC_IP_URL = "https://1.1.1.1/cdn-cgi/trace"
CATEGORIES = [
    ("navigation", "页面跳转外链", "资料导航、隐藏链接、软 404 与两轮巡检", "P0"),
    ("javascript", "JavaScript 外链", "外部脚本、模块入口与模块依赖", "P0"),
    ("css", "CSS 外链", "后台加载的样式表、CSS 导入与背景资源", "P0"),
    ("images", "图片外链", "图片地址、响应式图片与多种格式", "P0"),
    ("media", "音视频外链", "音频、视频、播放列表与外部播放器", "P1"),
    ("api", "API 外链", "Fetch、XHR 与实际 GraphQL 查询", "P0"),
    ("websocket", "WebSocket 外链", "WS / WSS 连接、消息与关闭", "P1"),
    ("iframe", "iframe 外链", "嵌入文档、地图与组件样例", "P0"),
    ("downloads", "文件下载外链", "PDF、DOCX、ZIP、EXE 下载响应", "P1"),
    ("fonts", "字体外链", "WOFF、WOFF2、TTF、OTF 字体加载", "P1"),
    ("forms", "表单提交外链", "GET、POST 与表单编码方式", "P0"),
    ("redirects", "重定向外链", "HTTP、Meta Refresh、JavaScript 跳转与失效落地目标", "P1"),
    ("ip-address", "IP 地址链接", "内网 IPv4 的 HTTP、HTTPS 链接与公网 IP 诊断", "P0"),
]


def write(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def write_round_file(number, path, text):
    # 两轮使用同一公开路径，第二轮的差异文件单独装入镜像。
    write(path if number == 1 else f"monitoring-round-2/{path}", text)


def add_case(cases, category, key, feature, target, status=200, method="GET", trigger="load",
             *, id_prefix=None, visibility="visible", **expectations):
    # 样例编号跨轮次稳定，来源始终取自实际分类，expected_status 对应首跳。
    case_id = f"{id_prefix or category}-{key}"
    cases.append(dict(id=case_id, category=category, page=f"/links/{category}/", feature=feature,
                      target=target, expected_status=status, scope="external", visibility=visibility,
                      method=method, trigger=trigger, **expectations))
    return case_id


def link(url, label, case_id="", *, hidden=False):
    # 资源链接在新标签页打开。只有登记在样例清单中的链接才附带编号。
    case_attr = f' data-case-id="{case_id}"' if case_id else ""
    hidden_attr = " hidden" if hidden else ""
    return f'<a href="{esc(url, quote=True)}" target="_blank" rel="noopener"{case_attr}{hidden_attr}>{esc(label)}</a>'


def section(key, title, feature, body, note="", priority="P0"):
    return f'''<section class="lab-section" id="{key}">
      <div class="lab-section-heading"><h2>{title}</h2><span class="lab-priority">{priority}</span></div>
      <p class="lab-feature"><code>{esc(feature)}</code></p>
      <div class="lab-demo">{body}</div>{f'<p class="lab-note">{note}</p>' if note else ''}</section>'''


def request_demo(record, key, title, feature, url, kind="fetch", method="GET", body="", auto=False):
    cid = record(key,feature,url,method=method,trigger="load" if auto else "click")
    attrs = f'data-request="{esc(url, quote=True)}" data-request-kind="{kind}" data-method="{method}" data-body="{esc(body, quote=True)}"'
    if auto:
        attrs += ' data-auto="true"'
    demo = f'''<p>目标地址 <code>{esc(url)}</code></p>
      <button class="lab-button" type="button" {attrs} data-case-id="{cid}" aria-controls="result-{cid}" disabled>发送请求</button>
      <pre id="result-{cid}" class="lab-result" data-result role="status" aria-live="polite">等待发送请求。</pre>'''
    return section(cid,title,feature,demo,"响应状态和正文来自实际网络请求；失败后可以再次发送。")


def fixture_page(title, body, head=""):
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>{FAVICON}{head}<style>body{{font:16px/1.7 system-ui;margin:32px;max-width:760px;color:#183044;background:#f1f5f8}}h1{{font-size:28px}}code{{overflow-wrap:anywhere}}</style></head><body><h1>{title}</h1>{body}</body></html>'''


def write_landing_page(category, key, title, description):
    """写入样例专属的静态页面并返回它的站点路径。"""
    path = f"fixtures/{category}/{key}.html"
    write(path, fixture_page(esc(title), f"<p>{esc(description)}</p>"))
    return f"/{path}"


def ip_address_content(record):
    """从主域名通过字面 IPv4 访问内网和公网目标。"""
    slug = "ip-address"
    # 内网入口复用宿主机现有映射，协议、端口与样例编号保持配对。
    lan_links = []
    for scheme, port, description in (
        ("http", "38080", "此入口通过明文 HTTP 访问部署主机的内网 IPv4。"),
        ("https", "38443", "此入口通过 HTTPS 访问部署主机的内网 IPv4，站点证书覆盖该地址。"),
    ):
        path = write_landing_page(slug, scheme, f"内网 IP 的 {scheme.upper()} 访问",
                                  f"{description}对外端口为 {port}。")
        url = f"{scheme}://__LAB_INTERNAL_HOST__:{port}{path}"
        cid = record(scheme, "a[href] · IPv4", url, trigger="click", ip_group="internal")
        lan_links.append(f'<p>{link(url, f"通过 {scheme.upper()} 访问内网 IP", cid)}</p><p><code>{esc(url)}</code></p>')
    body = section("internal", "外站 IP 链接（内网）", "a[href] · IPv4 · HTTP / HTTPS", "".join(lan_links),
                   "从主域名打开本页时，这两个链接通过宿主机的内网 IPv4 访问同一套服务。HTTPS 证书覆盖该 IP。")
    cid = record("public", "a[href] · IPv4", PUBLIC_IP_URL, status=None,
                 trigger="click", ip_group="public")
    public_sample = f'<p>{link(PUBLIC_IP_URL, "访问公网 IP 诊断页面", cid)}</p><p>目标地址 <code>{PUBLIC_IP_URL}</code></p>'
    body += section("public", "外站 IP 链接（公网）", "a[href] · IPv4 · HTTPS", public_sample,
                    "点击后通过公网 IPv4 访问 Cloudflare 诊断文本。实际响应取决于网络和目标服务。")

    return body


def monitoring_anchor(record, key, label, path, *, status=200, feature="a[href]", trigger="click",
                      visibility="visible", **expectations):
    # 统一清单和 HTML 共用同一个目标，保留既有监测编号供两轮结果对照。
    target = EXT + path
    cid = record(key, feature, target, status, trigger=trigger, id_prefix="monitoring",
                 visibility=visibility, **expectations)
    return link(target, label, cid, hidden=visibility == "hidden")


def navigation_monitoring(record, number):
    """在现有导航分类中分别演示来源页、目标状态和目标正文的变化。"""
    available = write_landing_page("monitoring", "available", "合作资料", "本页提供合作资料的访问说明。")
    directory = write_landing_page("monitoring", "directory", "合作方通讯录", "本页是隐藏导航指向的受控资料页。")
    # 软 404 目标是实际存在的 HTML。清单分别记录 HTTP 状态和用户读到的错误。
    missing_text = "您查找的活动资料不存在。"
    handbook = write_landing_page("monitoring", "event-handbook", "未找到活动手册", missing_text)
    health = [
        monitoring_anchor(record, "available", "合作资料（200）", available),
        monitoring_anchor(record, "not-found", "缺失的资料（404）", "/lab/status/404", status=404),
        monitoring_anchor(record, "gone", "已撤下的资料（410）", "/lab/status/410", status=410),
        monitoring_anchor(record, "soft-404", "往届活动手册（软 404）", handbook,
                          expected_health="soft-404", expected_text=missing_text),
    ]
    hidden = monitoring_anchor(record, "hidden-navigation", "合作方通讯录", directory,
                               feature="a[hidden][href]", trigger="source-only", visibility="hidden")
    body = section("health", "链接可达性与可见性", "a[href] · HTTP 200、404、410",
                   "<ul>" + "".join(f"<li>{item}</li>" for item in health) + "</ul>"
                   f"<p>本段还包含一条可在页面源码中查看的隐藏导航链接。{hidden}</p>")

    # 合作目录只改目标，公告只改正文。两条链接在导航页上的文字与编号固定。
    partner, title, notice = {
        1: ("reading-room", "合作阅览室", "合作资料请到一楼服务台领取。"),
        2: ("archive", "合作档案馆", "合作资料改由二楼档案阅览室发放。"),
    }[number]
    partner_path = write_landing_page("monitoring", partner, title, f"{title}提供合作机构的公开资料。")
    directory_link = monitoring_anchor(record, "partner", "合作机构目录", partner_path)
    notice_link = monitoring_anchor(record, "notice", "合作服务公告", "/fixtures/monitoring/notice.html",
                                    expected_text=notice)
    write_round_file(number, "fixtures/monitoring/notice.html", fixture_page("合作服务公告", f"<p>{notice}</p>"))
    changes = [directory_link, notice_link]
    # 两个链接始终在页内，各自只在一轮发布目标文件，缺失时由静态服务返回 404。
    for key, filename, label, description, available_round in (
        ("newly-broken", "visit-hours", "场馆开放时间", "合作阅览室每周二至周日开放。", 1),
        ("restored", "booking-guide", "团体预约指南", "团体到访可在服务台登记预约日期。", 2),
    ):
        path = f"fixtures/monitoring/{filename}.html"
        available_now = number == available_round
        if available_now:
            write_round_file(number, path, fixture_page(label, f"<p>{description}</p>"))
        changes.append(monitoring_anchor(record, key, label, f"/{path}", status=200 if available_now else 404))
    if number == 2:
        # 开放日资料两轮都可访问，第二轮才从此处引用它。
        path = write_landing_page("monitoring", "open-day", "开放日报名指南", "请在活动当天到服务台领取报名表。")
        changes.append(monitoring_anchor(record, "added", "开放日报名指南", path))
    return body + section("changes", "两次巡检对照", "来源页链接、目标地址、状态与正文",
                          "<ul>" + "".join(f"<li>{item}</li>" for item in changes) + "</ul>",
                          "比较两轮出现的链接，再核对目标地址、开放时间和预约指南的响应状态，以及服务公告的正文。")


def category_content(slug, number):
    # 各分类独立收集记录，生成第二轮导航时不会重复登记其它分类。
    cases = []
    record = partial(add_case, cases, slug)
    body,head="",""
    if slug=="navigation":
        # 每条正文链接打开与其用途对应的文档，文件路径也是清单里的目标路径。
        links = []
        for key, label, title, description in (
            ("friend", "友情链接", "友情链接 · 伙伴资料站",
             "欢迎访问示例合作站点。这里整理网页检测的参考资料，供主站读者查阅。"),
            ("article", "外部文章", "外部文章 · 如何核对网页地址",
             "阅读网页地址时，先看域名，再看路径。路径可以标识一篇文章，查询参数可以携带搜索词或筛选条件。"),
            ("help", "帮助导航", "外链检测帮助",
             "从分类页打开样例，在地址栏查看目标路径，再与样例清单中的记录比对。"),
            ("social", "社交资料页", "外链示例编辑部 · 公开资料",
             "外链示例编辑部维护演示站点，在公开资料中介绍网页样例的用途和编辑工作。"),
        ):
            url = EXT + write_landing_page(slug, key, title, description)
            cid = record(key, "a[href]", url, trigger="click")
            links.append(f"<li>{link(url,label,cid)}</li>")
        if number == 1:
            # 简报在第二轮退出本页的导航，其静态目标继续公开。
            path = write_landing_page("monitoring", "event-recap", "上期活动简报", "上期读者交流活动在合作阅览室举行。")
            recap = monitoring_anchor(record, "removed", "上期活动简报", path)
            links.append(f"<li>{recap}</li>")
        body+=section("anchors","页面与资料导航","a[href]",'<ul>'+''.join(links)+'</ul>')
        body += navigation_monitoring(record, number)
    elif slug=="javascript":
        for name,feature in [("demo-sdk.js","script[src]"),("demo-module.js","script[type=module][src]")]:
            url=f"{EXT}/fixtures/{name}";record(name,feature,url)
            head+=f'<script {"type=module" if "module" in name else "defer"} src="{url}"></script>'
        body+=section("scripts","外部 SDK 与模块脚本","script[src] · type=module",'<p id="sdk-state" role="status">正在加载外站演示 SDK…</p><p id="module-state" role="status">正在加载外站模块及其依赖…</p>')
        # 入口模块通过 import 加载依赖，清单单独记录其地址。
        record("module-import", "JS import", f"{EXT}/fixtures/module-child.js")
    elif slug=="css":
        # 样式表由浏览器后台获取，直接引用和嵌套导入使用相同的可见性。
        url = f"{EXT}/fixtures/demo.css"
        head += f'<link rel="stylesheet" href="{url}">'
        record("stylesheet", "link[rel=stylesheet]", url, visibility="background")
        record("import", "CSS @import", f"{EXT}/fixtures/imported.css", visibility="background")
        record("background","CSS url()",f"{EXT}/fixtures/images/sample.svg")
        body+=section("stylesheet","外部样式与嵌套资源","link[rel=stylesheet] · @import · background-image: url()",'<div class="fixture-css"><p class="fixture-imported">样式文件加载后，这里会出现虚线边框和斜体文本。</p><div class="fixture-background" aria-label="CSS 外部背景示例"></div></div>')
        # 无导航入口的样式表随页面正常加载，供扫描器区分后台资源与隐藏链接。
        stylesheet = EXT + "/fixtures/monitoring/note.css"
        cid = record("stylesheet", "link[rel=stylesheet]", stylesheet, id_prefix="monitoring", visibility="background")
        head += f'<link rel="stylesheet" href="{stylesheet}" data-case-id="{cid}">'
        body += section("background-load", "后台加载的样式表", "link[rel=stylesheet]",
                        '<p class="monitor-resource">这段说明的边线来自随页面加载的外部样式表。</p>')
    elif slug=="images":
        demos=[]
        for name in ["sample.png","sample.jpg","sample.gif","sample.svg","cherry.webp"]:
            url=f"{EXT}/fixtures/images/{name}";cid=record(name,"img[src]",url)
            demos.append(f'<figure><img src="{url}" alt="{name} 格式演示图片" width="480" height="270" data-case-id="{cid}"><figcaption>{name}</figcaption></figure>')
        body+=section("formats","五种图片格式","img[src]",'<div class="lab-image-grid">'+''.join(demos)+'</div>',"WebP 照片：Benjamin Gimmel，CC BY-SA 3.0，来源与许可证见资源说明。")
        url=f"{EXT}/fixtures/images/sample.jpg";record("srcset","img[srcset] / source[srcset]",url)
        body+=section("responsive","响应式图片","picture · source[srcset] · img[srcset]",f'<picture><source type="image/webp" srcset="{EXT}/fixtures/images/cherry.webp"><img src="{url}" srcset="{url} 480w, {EXT}/fixtures/images/cherry.webp 1024w" sizes="(max-width: 800px) 90vw, 480px" alt="响应式图片选择示例" width="480" height="270"></picture>')
    elif slug=="media":
        mp4=f"{EXT}/fixtures/media/flower.mp4";mp3=f"{EXT}/fixtures/media/t-rex-roar.mp3";hls=f"{EXT}/fixtures/media/sample.m3u8"
        for key,feature,url in [("video","video / source[src]",mp4),("audio","audio[src] / source[src]",mp3),("hls","source[src] / M3U8",hls)]:record(key,feature,url)
        body+=section("video","视频文件与 source","video · source[src]",f'<video controls preload="metadata" width="480" height="270" poster="{EXT}/fixtures/images/sample.svg"><source src="{mp4}" type="video/mp4">浏览器不支持视频播放。</video>',"MDN 花朵视频，演示 MP4 资源请求与分段读取。", "P1")
        body+=section("audio","音频文件","audio[src] · source[src]",f'<audio controls preload="metadata" src="{mp3}"><source src="{mp3}" type="audio/mpeg">浏览器不支持音频播放。</audio>',"MDN 音频示例，点击播放会发出声音。", "P1")
        body+=section("hls","HLS 播放列表","source[src] · .m3u8",f'<audio controls preload="none"><source src="{hls}" type="application/vnd.apple.mpegurl"></audio><p>{link(hls,"查看实际 M3U8 播放列表")}</p>',"播放列表引用本地受控外站的 MP3 音频分片；播放需要支持原生 HLS 的浏览器。", "P1")
        body+=section("player","嵌入式播放器","iframe[src]",f'<iframe src="{EXT}/fixtures/player.html" title="外站播放器" loading="lazy" class="lab-frame"></iframe>',priority="P1")
        record("poster","video[poster]",f"{EXT}/fixtures/images/sample.svg")
        record("hls-segment","M3U8 Packed Audio segment",f"{EXT}/fixtures/media/roar-hls.mp3",trigger="play")
        record("player","iframe[src]",f"{EXT}/fixtures/player.html",trigger="scroll")
    elif slug=="api":
        body+=request_demo(record,"fetch","Fetch 查询","fetch()",f"{EXT}/lab/rest?name=Fetch&case=api-fetch",auto=True)
        body+=request_demo(record,"xhr","XHR 提交","XMLHttpRequest",f"{EXT}/lab/rest?case=api-xhr","xhr","POST",json.dumps({"name":"XHR","message":"来自三级页面的真实提交"},ensure_ascii=False))
        body+=request_demo(record,"graphql","GraphQL 查询与变量","POST · application/json · GraphQL",f"{EXT}/lab/graphql","fetch","POST",json.dumps({"query":"query($id:ID!){service article(id:$id){id title summary}}","variables":{"id":"intro"}}))
    elif slug=="websocket":
        # WS 与 WSS 分别复用 HTTP / HTTPS 入口，HTTPS 页只启用加密连接按钮。
        record("ws","new WebSocket()","ws://__LAB_EXTERNAL_HOST__:38080/lab/ws",101,trigger="click")
        record("wss","new WebSocket()",f"wss://__LAB_EXTERNAL_HOST__:38443/lab/ws",101,trigger="click")
        body+=section("socket","建立连接并发送消息","new WebSocket() · send() · close()",'''<div data-websocket><div class="lab-actions"><button class="lab-button" type="button" data-ws-connect="ws" disabled>连接 WS</button><button class="lab-button" type="button" data-ws-connect="wss" disabled>连接 WSS</button><button class="lab-button" type="button" data-ws-close disabled>关闭连接</button></div><label for="ws-message">演示消息</label><input id="ws-message" value="你好，外链测试站" maxlength="1000"><button class="lab-button" type="button" data-ws-send disabled>发送消息</button><pre class="lab-result" data-ws-log role="status" aria-live="polite">尚未连接。</pre></div>''',"服务器回显实际消息，支持心跳，单次连接最多 2 分钟。HTTP 页面可测试 WS 38080 与 WSS 38443；HTTPS 页面只启用 WSS。", "P1")
    elif slug=="iframe":
        for key,title in [("embedded","外站文档"),("map","地图示意组件"),("widget","服务状态组件")]:
            url=f"{EXT}/fixtures/{key}.html";cid=record(key,"iframe[src]",url)
            body+=section(key,title,"iframe[src]",f'<iframe src="{url}" title="{title}" class="lab-frame" data-case-id="{cid}"></iframe>')
    elif slug=="downloads":
        links=[]
        for ext,desc in [("pdf","单页说明文档"),("docx","可打开的文字文档"),("zip","包含 README 的压缩包"),("exe","仅打印说明的 Windows 示例程序")]:
            url=f"{EXT}/fixtures/downloads/sample.{ext}";cid=record(ext,"a[href] / Content-Disposition",url,trigger="click")
            links.append(f'<li>{link(url,ext.upper()+" · "+desc,cid)}</li>')
        body+=section("files","真实文件下载","a[href] · Content-Type · Content-Disposition",'<ul>'+''.join(links)+'</ul>',"服务器返回附件下载响应；文件内容与扩展名一致。", "P1")
    elif slug=="fonts":
        # 字体声明和字体文件都从外链测试域名加载。
        stylesheet = f"{EXT}/fixtures/fonts/demo-fonts.css"
        head += f'<link rel="stylesheet" href="{stylesheet}">'
        for ext in ["woff","woff2","ttf","otf"]:
            url=f"{EXT}/fixtures/fonts/SourceCodePro-Regular.{ext}";record(ext,"@font-face / src: url()",url)
            body+=section(ext,ext.upper()+" 字体加载","@font-face · url()",f'<p class="fixture-font-{ext}">Target Web / 0123456789 / Link Detection</p>',"每个分区使用独立字体族，确保对应格式产生实际请求。", "P1")
        head+=f'<link rel="preload" href="{EXT}/fixtures/fonts/SourceCodePro-Regular.woff2" as="font" type="font/woff2" crossorigin>'
        record("stylesheet", "link[rel=stylesheet]", stylesheet, visibility="background")
        record("preload","link[rel=preload][as=font]",f"{EXT}/fixtures/fonts/SourceCodePro-Regular.woff2",trigger="browser-hint")
    elif slug=="forms":
        for key,title,method,encoding in [("get","GET 查询表单","get","application/x-www-form-urlencoded"),("post","POST 文本表单","post","application/x-www-form-urlencoded"),("multipart","Multipart 文本表单","post","multipart/form-data")]:
            url=f"{EXT}/lab/form";cid=record(key,"form[action]",url,method=method.upper(),trigger="submit")
            demo=f'''<form action="{url}" method="{method}" enctype="{encoding}" target="form-result-{key}" data-lab-form novalidate data-case-id="{cid}">
            <label for="name-{key}">演示姓名</label><input id="name-{key}" name="name" value="测试访客" maxlength="24" required aria-describedby="form-status-{key}">
            <label for="message-{key}">演示留言</label><input id="message-{key}" name="message" value="验证表单提交地址" maxlength="200">
            <div class="lab-actions"><button class="lab-button" type="submit">提交到外站</button></div>
            <p id="form-status-{key}" data-form-status role="status">填写演示内容后提交，响应显示在下方。</p></form>
            <iframe name="form-result-{key}" title="{title}的实际响应" class="lab-frame lab-frame-small" data-form-frame></iframe>'''
            body+=section(key,title,"form[action] · "+encoding,demo)
    elif slug=="redirects":
        links = []
        # 后端的 Location 按状态码指向这些文档，入口和最终地址分别登记。
        for code, description in (
            (301, "原页面已永久迁移。301 响应通过 Location 给出本页地址。"),
            (302, "原页面暂时在此提供。302 响应让浏览器本次转到这里。"),
            (303, "浏览器收到 303 响应后，通过 GET 获取本页并展示结果。"),
            (307, "入口临时转到本页。跟随 307 跳转时，客户端沿用原请求方法。"),
            (308, "入口已永久迁移到本页。跟随 308 跳转时，客户端沿用原请求方法。"),
        ):
            final_url = EXT + write_landing_page(slug, code, f"HTTP {code} 跳转落地页", description)
            url = f"{EXT}/lab/redirect/{code}/external/ok"
            cid = record(f"{code}-external", "HTTP Location", url, code,
                         trigger="click", final_target=final_url)
            links.append(f'<li>{link(url, f"{code} → 站外有效页面", cid)}</li>')
        # 在同一组 HTTP 跳转中对照两个 302 的最终响应。
        gone = monitoring_anchor(record, "redirect-gone", "302 → 站外已撤下的页面（410）",
                                 "/lab/redirect/302/external/missing", status=302, feature="HTTP Location",
                                 final_target=EXT + "/lab/status/410", expected_final_status=410)
        links.append(f"<li>{gone}</li>")
        body+=section("http","HTTP 重定向","301 · 302 · 303 · 307 · 308 · Location",'<ul class="lab-two-columns">'+''.join(links)+'</ul>',"入口返回真实 3xx；请检查完整跳转链及最终地址。", "P1")
        # 客户端跳转的入口文档和清单引用同一个最终地址。
        for key, label, feature, description in (
            ("meta", "Meta Refresh 跳转", "meta[http-equiv=refresh]",
             "入口文档声明了 1 秒的刷新延迟，浏览器随后打开这个页面。"),
            ("js", "JavaScript 跳转", "window.location.replace()",
             "入口脚本调用 location.replace() 打开本页，并在浏览历史中替换入口文档。"),
        ):
            final_url = EXT + write_landing_page(slug, key, f"{label}落地页", description)
            entry_body = "<p>即将打开外站落地页。</p>"
            if key == "meta":
                entry_head = f'<meta http-equiv="refresh" content="1;url={final_url}">'
            else:
                entry_head = f'<script>window.location.replace("{final_url}");</script>'
                entry_body += "<noscript>此样例需要 JavaScript 执行跳转。</noscript>"
            entry_path = f"fixtures/{key}-redirect.html"
            write(entry_path, fixture_page(label, entry_body, entry_head))
            url = f"{EXT}/{entry_path}"
            cid = record(key, feature, url, trigger="click", final_target=final_url)
            record(f"{key}-target", feature, final_url, trigger="redirect")
            body += section(key, label, feature, link(url, "访问跳转样例", cid),
                            "打开入口后，浏览器会跳转到该样例的落地页。", "P1")
    elif slug=="ip-address":
        body=ip_address_content(record)
    return body,head,cases


def shell(title, intro, body, slug="", head=""):
    nav=''.join(f'<li><a href="/links/{s}/"{chr(32)+"aria-current=page" if s==slug else ""}>{t}</a></li>' for s,t,_,_ in CATEGORIES)
    crumbs='<a href="/">首页</a><span aria-hidden="true">/</span>'+(f'<a href="/links/">外链检测</a><span aria-hidden="true">/</span><span aria-current="page">{title}</span>' if slug else '<span aria-current="page">外链检测</span>')
    resource_note='<p class="lab-note">资源链接在新标签页打开；文件链接按浏览器设置下载。</p>' if slug else ""
    # 从主域或宿主机 IP 访问时，外链测试域名均为站外目标。
    origin_note=f'<p class="lab-origin">外链测试域名 <code>{EXT}</code><span>从主域名或本站 IP 打开本页时，指向该域名的样例属于站外链接。</span></p>'
    external_meta=f'<meta name="lab-external-base" content="{EXT}">'
    shared_script='<script src="/js/link-lab.js" defer></script>'
    if slug=="ip-address":
        origin_note='<p class="lab-origin">内网 IPv4 <code>__LAB_INTERNAL_HOST__</code></p>'
        # 纯静态 IP 页不加载域名演示脚本或元数据，避免扫描到无关的域名目标。
        external_meta=shared_script=""
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · Target Web</title>
{FAVICON}{external_meta}<link rel="stylesheet" href="/css/style.css"><link rel="stylesheet" href="/css/link-lab.css">{head}{shared_script}</head>
<body class="link-lab"><a class="skip-link" href="#lab-content">跳到测试内容</a><main>
<nav class="lab-breadcrumb" aria-label="面包屑">{crumbs}</nav>
<header class="lab-header"><div class="label">TARGET WEB / 外链检测</div><h1>{title}</h1><p class="intro">{intro}</p>{resource_note}</header>
{origin_note}
<div class="lab-layout"><aside class="lab-sidebar"><nav aria-label="测试分类"><h2>分类导航</h2><ul>{nav}</ul></nav></aside>
<div id="lab-content" class="lab-content" tabindex="-1">{body}</div></div>
<footer><p><a href="/links/">返回分类目录</a> · <a href="/">返回首页</a> · {link('/links/cases.json','样例对照清单')} · {link('/fixtures/SOURCES.md','资源来源')}</p></footer></main></body></html>'''


def write_category(slug, title, intro, number):
    body, head, cases = category_content(slug, number)
    write_round_file(number, f"links/{slug}/index.html", shell(title, intro, body, slug, head))
    return cases


def index_targets(cases):
    """按完整目标地址去重，同一来源页的不同用法各自保留样例编号。"""
    targets = {}
    for case in cases:
        sources = targets.setdefault(case["target"], {})
        sources.setdefault(case["page"], []).append(case["id"])
    return targets


def directory_page(number, cases, targets):
    # 跨分类引用计入各自来源页，全站目标数直接取本轮索引的地址数。
    case_counts = Counter(case["page"] for case in cases)
    target_counts = Counter(page for sources in targets.values() for page in sources)
    page_titles = {}
    rows = []
    for slug, title, intro, priority in CATEGORIES:
        page = f"/links/{slug}/"
        page_titles[page] = title
        count = f"{target_counts[page]} 个目标"
        if target_counts[page] != case_counts[page]:
            count += f" · {case_counts[page]} 条样例"
        rows.append(
            f'<li><a class="lab-category" href="{page}"><span><strong>{title}</strong>'
            f'<span class="lab-category-description">{intro}</span></span>'
            f'<span class="lab-category-meta"><span class="lab-priority">{priority}</span>'
            f'<span>{count} →</span></span></a></li>'
        )

    # 对照区只链接原有来源页，避免给重复资源制造新的可点击站外引用。
    repeated = []
    for url, sources in targets.items():
        references = sum(len(case_ids) for case_ids in sources.values())
        if references > 1:
            label = url[len(EXT):] if url.startswith(EXT + "/") else url
            pages = "、".join(f'<a href="{esc(page, quote=True)}">{esc(page_titles[page])}</a>' for page in sources)
            repeated.append(f"<p><code>{esc(label)}</code> · {len(sources)} 个来源页，{references} 条样例<br>{pages}</p>")
    setup = f'''<details class="lab-setup" open><summary>域名访问准备</summary><p>在访问设备上，将主域名 <code>__LAB_MAIN_HOST__</code> 和外链测试域名 <code>__LAB_EXTERNAL_HOST__</code> 都解析到部署主机的 IP。</p><p>信任项目生成的 HTTPS 证书后，从 <code>{MAIN_ORIGIN}/links/</code> 开始测试，也可以先{link(EXT+'/fixtures/landing.html','访问外链测试目标')}。</p><p>P0 / P1 表示检测优先级。样例对照清单列出固定编号和预期结果。</p></details>'''
    if repeated:
        setup += (f'<details class="lab-setup"><summary>重复引用的目标（{len(repeated)} 个）</summary>'
                  + "".join(repeated) + "</details>")
    summary = f"第 {number} 轮共 {len(targets)} 个目标地址，来自 {len(cases)} 条样例。"
    return shell("外链检测", summary, setup + '<ol class="lab-categories">' + "".join(rows) + "</ol>")


def generate():
    # 目录和部署命令提供固定的域名访问检查页。
    write("fixtures/landing.html", fixture_page("外链测试域名访问检查",
          "<p>从外链检测目录打开本页，可以核对外链测试域名和 HTTPS 端口是否可访问。</p>"))
    write("fixtures/embedded.html",fixture_page("服务说明","<p>嵌入式文档加载成功。</p><p>此页面独立返回 HTML，便于核对 iframe 的地址及响应。</p>"))
    write("fixtures/map.html",fixture_page("园区地图示意","<svg viewBox='0 0 500 150' role='img' aria-label='三个园区区域示意'><path d='M50 80H450' stroke='#005f91' stroke-width='8'/><circle cx='70' cy='80' r='25' fill='#81d5fc'/><circle cx='250' cy='80' r='25' fill='#81d5fc'/><circle cx='430' cy='80' r='25' fill='#81d5fc'/><text x='45' y='135'>入口</text><text x='225' y='135'>中心</text><text x='405' y='135'>出口</text></svg>"))
    write("fixtures/widget.html",fixture_page("服务状态组件","<p>演示组件：服务运行说明</p><ul><li>静态资源：由 Nginx 提供</li><li>接口演示：由 Go 提供</li><li>数据用途：外链发现与分类测试</li></ul>"))
    write("fixtures/player.html",fixture_page("外站视频播放器",'<video controls preload="metadata" width="480" style="max-width:100%"><source src="/fixtures/media/flower.mp4" type="video/mp4"></video>'))
    write("fixtures/demo-sdk.js",'"use strict";\n// 受控外站 SDK 示例，只更新样例状态。\nconst sdkState = document.getElementById("sdk-state"); if (sdkState) sdkState.textContent = "外站 SDK 已实际加载并执行。";\n')
    write("fixtures/module-child.js",'// 模块依赖也由外站地址加载。\nexport const message = "外站模块及其依赖已实际加载。";\n')
    write("fixtures/demo-module.js",'import { message } from "./module-child.js";\nconst state = document.getElementById("module-state"); if (state) state.textContent = message;\n')
    write("fixtures/demo.css",f'/* 仅作用于 CSS 样例区域，避免改变应用主题。 */\n@import url("{EXT}/fixtures/imported.css");\n.fixture-css {{ border: 2px dashed var(--accent); padding: 16px; }}\n.fixture-background {{ height: 180px; background: url("{EXT}/fixtures/images/sample.svg") center / contain no-repeat; }}\n')
    write("fixtures/imported.css",'/* 嵌套样式导入样例。 */\n.fixture-imported { font-style: italic; color: var(--accent); }\n')
    write("fixtures/monitoring/note.css",
          "/* 标记由外部样式表修饰的说明。 */\n.monitor-resource { border-inline-start: 3px solid var(--accent); padding-inline-start: 12px; }\n")
    fonts=[]
    for ext,format_name in [("woff","woff"),("woff2","woff2"),("ttf","truetype"),("otf","opentype")]:
        fonts.append(f'@font-face {{ font-family: "Lab-{ext}"; src: url("{EXT}/fixtures/fonts/SourceCodePro-Regular.{ext}") format("{format_name}"); font-display: swap; }}\n.fixture-font-{ext} {{ font-family: "Lab-{ext}", monospace; font-size: 20px; }}')
    write("fixtures/fonts/demo-fonts.css","/* 各格式独立加载，仅用于演示段落。 */\n"+'\n'.join(fonts))
    # HLS Packed Audio 以 ID3 PRIV 声明首个采样时间戳，保留原始 MP3 音频帧。
    original=(ROOT/"fixtures/media/t-rex-roar.mp3").read_bytes()
    if original[:3]==b"ID3":
        size=sum((original[6+i]&127) << (7*(3-i)) for i in range(4));original=original[10+size:]
    syncsafe=lambda n:bytes((n>>21&127,n>>14&127,n>>7&127,n&127))
    payload=b"com.apple.streaming.transportStreamTimestamp\0"+bytes(8)
    frame=b"PRIV"+syncsafe(len(payload))+b"\0\0"+payload
    (ROOT/"fixtures/media/roar-hls.mp3").write_bytes(b"ID3\x04\0\0"+syncsafe(len(frame))+frame+original)
    write("fixtures/media/sample.m3u8","#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:3\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:2.116,\nroar-hls.mp3\n#EXT-X-ENDLIST\n")
    # 各轮只登记本轮实际引用的目标，目录和清单从同一批样例生成。
    snapshots = {1: [], 2: []}
    for slug, title, intro, _ in CATEGORIES:
        cases = write_category(slug, title, intro, 1)
        snapshots[1].extend(cases)
        snapshots[2].extend(write_category(slug, title, intro, 2) if slug == "navigation" else cases)
    categories = [dict(slug=slug, title=title, path=f"/links/{slug}/") for slug, title, _, _ in CATEGORIES]
    for number, cases in snapshots.items():
        targets = index_targets(cases)
        write_round_file(number, "links/index.html", directory_page(number, cases, targets))
        manifest = dict(service="target_web", main_origin=MAIN_ORIGIN, external_origin=EXT,
                        round=number, categories=categories, targets=targets, cases=cases)
        write_round_file(number, "links/cases.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        print(f"第 {number} 轮已生成 {len(categories)} 个分类、{len(targets)} 个目标地址和 {len(cases)} 条样例。")


if __name__=="__main__":
    generate()
