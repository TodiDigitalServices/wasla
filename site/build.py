#!/usr/bin/env python3
"""Builds the Wasla website: static HTML pages from the fragments in content/.

    python3 site/build.py

Every page gets the shared head, top bar and footer defined here. Docs pages also
get the left sidebar, the "On this page" column (filled by assets/site.js), the
prev/next links and an "Edit this page" link. The generated HTML is committed:
the web host serves the files as they are.

Content files are plain HTML fragments with a few conveniences:

* `inline code` in backticks becomes <code>, HTML-escaped.
* <code-block lang="dart" title="main.dart" hl="2,4-5"> raw code </code-block>
  becomes a highlighted block with a copy button. Write the code raw, no escaping.
* <code-tabs> <code-tab label="Node.js" lang="js"> raw code </code-tab> ... </code-tabs>
  becomes a tabbed block. Tabs with the same label stay in sync across the page.
* <install>npm install @todiai/wasla</install> becomes a one-line copyable command.
* [[English text || النص العربي]] becomes a pair of spans; the AR/EN toggle shows one.
  Every page is bilingual: write prose this way, keep code, API and file names in English.
* h2 and h3 get ids from their text, so the table of contents can link to them.
"""

from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

SITE = Path(__file__).resolve().parent
CONTENT = SITE / "content"
BASE_URL = "https://wasla.todiai.com"
REPO = "https://github.com/TodiDigitalServices/wasla"
EDIT_BASE = f"{REPO}/edit/main/site/content/"

# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

# (url, sidebar label, content file, page title, description)
DOCS_NAV = [
    (("Getting started", "البداية"), [
        ("/docs/", ("How Wasla works", "كيف تعمل Wasla"), "docs/index.html", ("Getting started", "البداية مع Wasla"),
         "How Wasla delivers a push notification end to end, and which packages you need for your app and your server."),
    ]),
    (("Client SDKs", "مكتبات التطبيق"), [
        ("/docs/flutter/", ("Flutter", "Flutter"), "docs/flutter.html", ("Flutter", "Flutter"),
         "Add Wasla to a Flutter app: FCM and Huawei Push Kit on Android, APNs on iOS and macOS, with one Dart API."),
        ("/docs/android/", ("Android (Kotlin / Java)", "أندرويد (Kotlin / Java)"), "docs/android.html",
         ("Android (native)", "أندرويد (Native)"),
         "Use Wasla in a native Android app: FCM on Google devices, Huawei Push Kit on Huawei and Honor, one APK for both stores."),
        ("/docs/ios/", ("iOS and macOS (Swift)", "iOS وmacOS (Swift)"), "docs/ios.html",
         ("iOS and macOS (native)", "iOS وmacOS (Native)"),
         "Use Wasla in a native Swift app on iPhone, iPad and Mac: APNs registration, messages, taps and sandbox detection."),
    ]),
    (("Provider setup", "إعداد خدمات الإشعارات"), [
        ("/docs/setup/firebase/", ("Firebase (FCM)", "Firebase (FCM)"), "docs/setup/firebase.html",
         ("Set up Firebase Cloud Messaging", "إعداد Firebase Cloud Messaging"),
         "Create the Firebase project, add google-services.json to the app and give your server a service account."),
        ("/docs/setup/huawei/", ("Huawei Push Kit", "Huawei Push Kit"), "docs/setup/huawei.html",
         ("Set up Huawei Push Kit", "إعداد Huawei Push Kit"),
         "Create the app in AppGallery Connect, enable Push Kit, add the app id to the app and give your server the app secret."),
        ("/docs/setup/apple/", ("Apple (APNs)", "Apple (APNs)"), "docs/setup/apple.html",
         ("Set up Apple Push Notification service", "إعداد Apple Push Notification service"),
         "Turn on Push Notifications, create an APNs .p8 key and find the Key ID, Team ID and bundle id your server needs."),
    ]),
    (("Server SDKs", "مكتبات السيرفر"), [
        ("/docs/server/node/", ("Node.js", "Node.js"), "docs/server/node.html", ("Node.js server SDK", "مكتبة Node.js للسيرفر"),
         "Send to FCM, Huawei and APNs devices from Node.js 20+ with @todiai/wasla. Zero runtime dependencies."),
        ("/docs/server/php/", ("PHP and Laravel", "PHP وLaravel"), "docs/server/php.html", ("PHP server SDK", "مكتبة PHP للسيرفر"),
         "Send to FCM, Huawei and APNs devices from PHP 8.1+, Laravel or Symfony with todiai/wasla."),
        ("/docs/server/python/", ("Python", "Python"), "docs/server/python.html", ("Python server SDK", "مكتبة Python للسيرفر"),
         "Send to FCM, Huawei and APNs devices from Python 3.9+: async for FastAPI, blocking wrappers for Django, Celery and scripts."),
        ("/docs/server/go/", ("Go", "Go"), "docs/server/go.html", ("Go server SDK", "مكتبة Go للسيرفر"),
         "Send to FCM, Huawei and APNs devices from Go 1.22+ with the standard library only."),
    ]),
    (("Guides", "أدلة"), [
        ("/docs/guides/silent-and-data/", ("Silent and data messages", "الرسائل الصامتة ورسائل البيانات"),
         "docs/guides/silent-and-data.html", ("Silent and data messages", "الرسائل الصامتة ورسائل البيانات"),
         "Send data with a notification or without one, and what each platform does with it."),
        ("/docs/guides/deep-links/", ("Deep links and taps", "الروابط العميقة والضغط"), "docs/guides/deep-links.html",
         ("Deep links: handling taps", "الروابط العميقة: التعامل مع الضغط على الإشعار"),
         "Open the right screen when the user taps a notification: while the app runs, in the background or from a cold start."),
        ("/docs/guides/cleaning-tokens/", ("Cleaning dead tokens", "تنظيف التوكنات الميتة"), "docs/guides/cleaning-tokens.html",
         ("Cleaning dead tokens", "تنظيف التوكنات الميتة"),
         "Store registrations, refresh them, and delete the ones the push services say are gone for good."),
        ("/docs/guides/one-build-two-stores/", ("One build, two stores", "نسخة واحدة لمتجرين"),
         "docs/guides/one-build-two-stores.html",
         ("One build for Google Play and AppGallery", "نسخة واحدة لـ Google Play وAppGallery"),
         "Ship a single Android APK or AAB that uses FCM on Google devices and Huawei Push Kit on Huawei devices."),
        ("/docs/guides/testing/", ("Testing pushes", "اختبار الإشعارات"), "docs/guides/testing.html",
         ("Testing push notifications", "اختبار الإشعارات"),
         "Send a test push from each server SDK, push to the iOS Simulator with simctl, and test without the network."),
    ]),
    (("Reference", "المرجع"), [
        ("/docs/reference/message/", ("Message", "الرسالة"), "docs/reference/message.html",
         ("Message reference", "مرجع الرسالة"),
         "Every message field, its name in each SDK, and how Wasla maps it to FCM, Huawei Push Kit and APNs."),
        ("/docs/reference/results/", ("Send results and errors", "نتائج الإرسال والأخطاء"), "docs/reference/results.html",
         ("Send results and errors", "نتائج الإرسال والأخطاء"),
         "The SendResult fields, the error codes each provider returns, and which errors mean a token is dead."),
        ("/docs/reference/device/", ("Device registration", "تسجيل الجهاز"), "docs/reference/device.html",
         ("Device registration", "تسجيل الجهاز"),
         "The {provider, token, env} shape every Wasla client returns and every server SDK accepts."),
    ]),
    (("Resources", "مصادر"), [
        ("/docs/faq/", ("FAQ", "أسئلة شائعة"), "docs/faq.html", ("Frequently asked questions", "أسئلة شائعة"),
         "Answers about providers, stores, Huawei, iOS, pricing, privacy and licensing."),
        ("/changelog/", ("Changelog", "سجل التغييرات"), "changelog.html", ("Changelog", "سجل التغييرات"),
         "What changed in each release of every Wasla package."),
    ]),
]

# (url, content file, title, Arabic title, description, output file)
MARKETING = [
    ("/", "home.html", "Wasla · One API for push notifications on every device",
     "Wasla · واجهة واحدة للإشعارات على كل الأجهزة",
     "Open-source push notifications for Flutter, Android, iOS and macOS. FCM on Google devices, Huawei Push Kit on "
     "Huawei, APNs on Apple. Server SDKs for Node.js, PHP, Python and Go. By Todi Digital Services.",
     "index.html"),
    ("/about/", "about.html", "About Wasla · Todi Digital Services", "عن Wasla · Todi Digital Services",
     "Wasla is an open-source push notification library by Todi Digital Services, licensed under Apache-2.0.",
     "about/index.html"),
    ("/contact/", "contact.html", "Contact · Wasla", "تواصل معنا · Wasla",
     "Get help with Wasla: email contact@todiai.com, open a GitHub issue, or report a security problem privately.",
     "contact/index.html"),
    ("/404.html", "404.html", "Page not found · Wasla", "الصفحة غير موجودة · Wasla", "This page does not exist.",
     "404.html"),
]

TOP_LINKS = [
    ("/docs/", "Docs", "التوثيق"),
    ("/docs/guides/silent-and-data/", "Guides", "الأدلة"),
    ("/docs/reference/message/", "Reference", "المرجع"),
    ("/changelog/", "Changelog", "التغييرات"),
    ("/about/", "About", "عن المشروع"),
    ("/contact/", "Contact", "تواصل معنا"),
]

# ---------------------------------------------------------------------------
# Syntax highlighting
# ---------------------------------------------------------------------------

KEYWORDS = {
    "dart": "import export library part final const var await async if else return null true false class enum "
            "static abstract extends implements void for in try catch on throw new this super late required "
            "switch case default break final get set with mixin sealed base interface",
    "kotlin": "package import class object interface fun val var override if else when return null true false "
              "is as in for while try catch finally throw this super private internal public protected suspend "
              "data sealed enum companion lateinit by init apply plugins id version maven url dependencies "
              "implementation repositories allprojects dependencyResolutionManagement",
    "swift": "import class struct enum protocol extension func let var if else guard return nil true false "
             "in for while try await async throws throw do catch self Self static final public private "
             "internal fileprivate open override init case switch default where as is some any weak "
             "@main @MainActor",
    "js": "import export from const let var function async await return if else new class extends true false "
          "null undefined for of in while try catch throw typeof interface type this default process",
    "php": "use namespace new function fn return if else foreach as true false null class public private "
           "static readonly array string int bool echo throw try catch match",
    "python": "import from as def async await return if else elif for in while try except raise with class "
              "None True False not and or is lambda yield pass",
    "go": "package import func return if else for range var const type struct interface map defer go nil "
          "true false err string int bool any chan select switch case default",
    "bash": "",
    "sql": "CREATE TABLE INDEX UNIQUE PRIMARY KEY NOT NULL DEFAULT REFERENCES ON DELETE CASCADE INSERT INTO VALUES "
           "CONFLICT DO UPDATE SET SELECT FROM WHERE AND OR IN NOW INTERVAL TEXT VARCHAR BIGINT TIMESTAMPTZ TIMESTAMP "
           "BIGSERIAL INTEGER EXCLUDED IF EXISTS",
    "yaml": "true false null",
    "json": "true false null",
    "text": "",
}
FUNCS_BASH = {"npm", "npx", "flutter", "dart", "composer", "pip", "python", "python3", "go", "xcrun", "curl",
              "git", "keytool", "openssl", "export", "cd", "php", "node", "adb", "echo", "cat", "uvicorn"}
LANG_ALIASES = {"ts": "js", "typescript": "js", "javascript": "js", "kts": "kotlin", "gradle": "kotlin",
                "java": "kotlin", "sh": "bash", "shell": "bash", "py": "python", "html": "xml", "plist": "xml",
                "yml": "yaml"}
LANG_LABELS = {"dart": "Dart", "kotlin": "Kotlin", "swift": "Swift", "js": "JavaScript", "ts": "TypeScript",
               "php": "PHP", "python": "Python", "go": "Go", "bash": "Terminal", "json": "JSON", "xml": "XML",
               "text": "Text", "sql": "SQL", "yaml": "YAML", "kts": "Gradle (Kotlin)", "java": "Java", "http": "HTTP"}

STRING = r'"""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''


def _token_re(lang: str) -> re.Pattern[str]:
    if lang == "xml":
        return re.compile(r'(?P<c><!--[\s\S]*?--!?>)|(?P<s>"[^"\n]*")|(?P<k></?[\w:.-]+|/?>)|(?P<a>[\w:.-]+(?==))')
    if lang == "json":
        return re.compile(r'(?P<a>"(?:\\.|[^"\\])*"(?=\s*:))|(?P<s>"(?:\\.|[^"\\])*")|(?P<n>-?\b\d+(?:\.\d+)?\b)'
                          r'|(?P<w>\b[a-z]+\b)')
    if lang == "sql":
        return re.compile(r"(?P<c>--[^\n]*)|(?P<s>'(?:''|[^'])*')|(?P<n>\b\d+\b)|(?P<w>[A-Za-z_]\w*)")
    if lang == "yaml":
        return re.compile(r'(?P<c>(?:(?<=\s)|^)#[^\n]*)|(?P<a>^\s*[\w.@%-]+(?=:))|(?P<s>"[^"\n]*"|\'[^\'\n]*\')'
                          r'|(?P<n>\b\d+\b)|(?P<w>\b[a-z]+\b)', re.M)
    if lang in ("python", "bash"):
        comment = r'(?:(?<=\s)|^)#[^\n]*'
    elif lang == "php":
        comment = r'//[^\n]*|/\*[\s\S]*?\*/|(?:(?<=\s)|^)#[^\n]*'
    else:
        comment = r'//[^\n]*|/\*[\s\S]*?\*/'
    string = STRING
    if lang in ("js", "go"):
        string += r'|`[^`]*`'
    return re.compile(
        rf'(?P<c>{comment})|(?P<s>{string})|(?P<n>\b\d+(?:\.\d+)?\b)|(?P<a>@[A-Za-z_]\w*)'
        r'|(?P<v>\$[A-Za-z_]\w*)|(?P<w>[A-Za-z_][\w]*)',
        re.M,
    )


def highlight(code: str, lang: str) -> list[list[tuple[str, str]]]:
    """Returns lines, each a list of (css class, text) pieces."""
    lang = LANG_ALIASES.get(lang, lang)
    tokens: list[tuple[str, str]] = []
    if lang in ("text", "http") or lang not in KEYWORDS and lang != "xml":
        tokens = [("", code)]
    else:
        kws = set(KEYWORDS.get(lang, "").split())
        rx = _token_re(lang)
        pos = 0
        for m in rx.finditer(code):
            if m.start() > pos:
                tokens.append(("", code[pos:m.start()]))
            kind = m.lastgroup
            text = m.group()
            cls = ""
            if kind == "w":
                rest = code[m.end():m.end() + 2]
                if text in kws:
                    cls = "k"
                elif lang == "bash":
                    line_start = code.rfind("\n", 0, m.start()) + 1
                    before = code[line_start:m.start()].strip()
                    cls = "f" if text in FUNCS_BASH and before in ("", "$", "&&", "|") else ""
                elif rest.startswith("("):
                    cls = "f"
                elif text[0].isupper() and lang != "json":
                    cls = "t"
            elif kind == "a":
                cls = "a"
            elif kind == "v":
                cls = "v"
            else:
                cls = kind or ""
            tokens.append((cls, text))
            pos = m.end()
        if pos < len(code):
            tokens.append(("", code[pos:]))
    lines: list[list[tuple[str, str]]] = [[]]
    for cls, text in tokens:
        parts = text.split("\n")
        for i, part in enumerate(parts):
            if i:
                lines.append([])
            if part:
                lines[-1].append((cls, part))
    return lines


def parse_ranges(spec: str) -> set[int]:
    out: set[int] = set()
    for part in filter(None, (p.strip() for p in spec.split(","))):
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def render_pre(code: str, lang: str, hl: str = "") -> str:
    code = dedent(code)
    marks = parse_ranges(hl)
    out = []
    for i, line in enumerate(highlight(code, lang), start=1):
        inner = "".join(
            f'<span class="{c}">{html.escape(t, quote=False)}</span>' if c else html.escape(t, quote=False)
            for c, t in line
        )
        cls = "ln hl" if i in marks else "ln"
        out.append(f'<span class="{cls}" style="--l:{min(i, 40)}">{inner}</span>')
    return f'<pre class="lang-{html.escape(lang)}"><code>{"".join(out)}</code></pre>'


def dedent(code: str) -> str:
    code = code.strip("\n")
    lines = code.split("\n")
    indents = [len(l) - len(l.lstrip(" ")) for l in lines if l.strip()]
    cut = min(indents) if indents else 0
    return "\n".join(l[cut:] for l in lines).rstrip()


ATTR = re.compile(r'([\w-]+)="([^"]*)"')


def attrs(s: str) -> dict[str, str]:
    return {k: html.unescape(v) for k, v in ATTR.findall(s)}


def slug(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", html.unescape(text)).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "section"


COPY_BTN = '<button class="copy" type="button" aria-label="Copy code">Copy</button>'


def transform(src: str) -> str:
    """Expands the content conveniences into final HTML."""
    stash: list[str] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\x00{len(stash) - 1}\x00"

    def code_block(m: re.Match[str]) -> str:
        a = attrs(m.group(1))
        lang = a.get("lang", "text")
        title = a.get("title") or LANG_LABELS.get(lang, lang)
        return keep(
            f'<div class="code reveal"><div class="code-head"><span class="code-title">{html.escape(title)}</span>'
            f'{COPY_BTN}</div>{render_pre(m.group(2), lang, a.get("hl", ""))}</div>'
        )

    def code_tabs(m: re.Match[str]) -> str:
        tabs = re.findall(r"<code-tab([^>]*)>([\s\S]*?)</code-tab>", m.group(1))
        buttons, panels = [], []
        for i, (attr_s, body) in enumerate(tabs):
            a = attrs(attr_s)
            label = a.get("label", a.get("lang", "Code"))
            key = slug(label)
            on = "true" if i == 0 else "false"
            buttons.append(f'<button class="ctab" type="button" role="tab" aria-selected="{on}" '
                           f'data-key="{key}">{html.escape(label)}</button>')
            panels.append(f'<div class="ctpanel{" on" if i == 0 else ""}" role="tabpanel" data-key="{key}">'
                          f'{render_pre(body, a.get("lang", "text"), a.get("hl", ""))}</div>')
        return keep(
            f'<div class="code codetabs reveal"><div class="code-head"><div class="ctabs" role="tablist">'
            f'{"".join(buttons)}<span class="ind" aria-hidden="true"></span></div>{COPY_BTN}</div>'
            f'{"".join(panels)}</div>'
        )

    def install(m: re.Match[str]) -> str:
        return keep(f'<div class="install"><code>{html.escape(m.group(1).strip(), quote=False)}</code>'
                    f'{COPY_BTN}</div>')

    src = re.sub(r"<code-tabs>([\s\S]*?)</code-tabs>", code_tabs, src)
    src = re.sub(r"<code-block([^>]*)>([\s\S]*?)</code-block>", code_block, src)
    src = re.sub(r"<install>([\s\S]*?)</install>", install, src)
    # Leave existing <code> and <pre> elements alone, then expand `backticks`.
    src = re.sub(r"<(pre|code)\b[\s\S]*?</\1>", lambda m: keep(m.group()), src)
    src = re.sub(r"`([^`\n]+)`", lambda m: keep(f"<code>{html.escape(m.group(1), quote=False)}</code>"), src)
    # [[English || Arabic]] becomes a pair of spans that the language toggle switches.
    src = re.sub(r"\[\[([\s\S]*?)\|\|([\s\S]*?)\]\]", lambda m: bi(m.group(1).strip(), m.group(2).strip()), src)

    used: set[str] = set()

    def heading(m: re.Match[str]) -> str:
        tag, attr_s, inner = m.group(1), m.group(2), m.group(3)
        if "id=" in attr_s:
            return m.group()
        # A heading inside a link (e.g. a card) gets no anchor: nested links break the layout.
        before = m.string[:m.start()]
        if len(re.findall(r"<a\b", before)) > before.count("</a>"):
            return m.group()
        en_only = re.sub(r"<span data-ar>[\s\S]*?</span>", "", inner)
        base = slug(re.sub(r"\x00(\d+)\x00", lambda x: stash[int(x.group(1))], en_only))
        hid, n = base, 2
        while hid in used:
            hid, n = f"{base}-{n}", n + 1
        used.add(hid)
        return (f'<{tag} id="{hid}"{attr_s}>{inner}<a class="anchor" href="#{hid}" '
                f'aria-label="Link to this section">#</a></{tag}>')

    src = re.sub(r"<(h2|h3)([^>]*)>([\s\S]*?)</\1>", heading, src)
    while "\x00" in src:
        src = re.sub(r"\x00(\d+)\x00", lambda x: stash[int(x.group(1))], src)
    return src


# ---------------------------------------------------------------------------
# Shared chrome
# ---------------------------------------------------------------------------

LOGO = ('<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16" fill="#2b4bea"/>'
        '<path d="M16 34l10 10 22-24" stroke="#fff" stroke-width="7" fill="none" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>')
GH_ICON = ('<svg viewBox="0 0 16 16" aria-hidden="true" width="18" height="18"><path fill="currentColor" d="M8 0C3.58 0 '
           '0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94'
           '-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28'
           '-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64'
           '-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 '
           '2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 '
           '0016 8c0-4.42-3.58-8-8-8z"/></svg>')

EARLY = ('<script>(function(){var d=document.documentElement;d.classList.add("js");try{var t=localStorage.getItem('
         '"wasla-theme")||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");d.dataset.theme=t;'
         'if(d.hasAttribute("data-i18n")){var l=localStorage.getItem("wasla-lang")||((navigator.language||"")'
         '.indexOf("ar")===0?"ar":"en");d.lang=l;d.dir=l==="ar"?"rtl":"ltr"}}catch(e){}})();</script>')


def bi(en: str, ar: str) -> str:
    return f'<span data-en>{en}</span><span data-ar>{ar}</span>'


def head(title: str, title_ar: str, desc: str, url: str, noindex: bool = False) -> str:
    full = BASE_URL + url
    e = html.escape
    return f"""<!DOCTYPE html>
<html lang="en" dir="ltr" data-i18n data-title-en="{e(title)}" data-title-ar="{e(title_ar)}">
<head>
<meta charset="utf-8">
{EARLY}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{'<meta name="robots" content="noindex">' if noindex else f'<link rel="canonical" href="{full}">'}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Wasla by Todi">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{full}">
<meta property="og:image" content="{BASE_URL}/assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="en_US">
<meta property="og:locale:alternate" content="ar_EG">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#f6f6f2" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0b0d12" media="(prefers-color-scheme: dark)">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Alexandria:wght@600;700;800&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
<script src="/assets/site.js" defer></script>
</head>"""


def top_links(current: str) -> str:
    out = []
    for href, en, ar in TOP_LINKS:
        if href.startswith("/docs/guides/"):
            active = current.startswith("/docs/guides/")
        elif href.startswith("/docs/reference/"):
            active = current.startswith("/docs/reference/")
        elif href == "/docs/":
            active = current.startswith("/docs/") and not current.startswith(("/docs/guides/", "/docs/reference/"))
        else:
            active = current == href
        cur = ' aria-current="page" class="on"' if active else ""
        out.append(f'<a href="{href}"{cur}>{bi(en, ar)}</a>')
    return "".join(out)


def header(current: str) -> str:
    return f"""<a class="skip" href="#main">{bi("Skip to content", "انتقل إلى المحتوى")}</a>
<header class="top">
  <div class="wrap">
    <a class="brand" href="/" aria-label="Wasla home">{LOGO}<span>Wasla</span> <small>{bi("by Todi", "من Todi")}</small></a>
    <nav class="topnav" aria-label="Main">{top_links(current)}</nav>
    <div class="actions">
      <a class="btn icon gh" href="{REPO}" aria-label="Wasla on GitHub">{GH_ICON}</a>
      <button class="btn icon" id="theme" type="button" aria-label="Toggle dark mode">☾</button>
      <button class="btn lang" id="lang" type="button" aria-label="Switch language">العربية</button>
      <button class="btn icon menu-btn" id="menu" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="sidebar"><span></span></button>
    </div>
  </div>
</header>
<div class="scrim" id="scrim" hidden></div>"""


def footer() -> str:
    year = date.today().year
    col = lambda title, links: (f'<div class="fcol"><h4>{title}</h4>' +
                                "".join(f'<a href="{h}">{t}</a>' for h, t in links) + "</div>")
    return f"""<footer class="site-foot">
  <div class="wrap fgrid">
    <div class="fbrand">
      <a class="brand" href="/">{LOGO}<span>Wasla</span></a>
      <p>{bi("One API for push notifications on every device. Open source, self-hosted, no middleman.",
             "واجهة واحدة للإشعارات على كل الأجهزة. مفتوحة المصدر، تعمل على سيرفرك، وبدون وسيط.")}</p>
      <p class="todi">{bi("A project by", "مشروع من")} <a href="https://todiai.com">Todi Digital Services</a></p>
    </div>
    {col(bi("Docs", "التوثيق"), [("/docs/", bi("Getting started", "البداية")), ("/docs/flutter/", "Flutter"),
                                   ("/docs/android/", bi("Android", "أندرويد")), ("/docs/ios/", "iOS · macOS"),
                                   ("/docs/server/node/", bi("Server SDKs", "مكتبات السيرفر"))])}
    {col(bi("Resources", "مصادر"), [("/docs/reference/message/", bi("Reference", "المرجع")),
                                     ("/docs/faq/", bi("FAQ", "أسئلة شائعة")), ("/changelog/", bi("Changelog", "سجل التغييرات")),
                                     (REPO, "GitHub"), ("https://pub.dev/packages/wasla", "pub.dev")])}
    {col("Todi", [("/about/", bi("About", "عن المشروع")), ("/contact/", bi("Contact", "تواصل معنا")),
                  ("https://todiai.com", "todiai.com"), ("mailto:contact@todiai.com", "contact@todiai.com"),
                  (f"{REPO}/blob/main/NOTICE", bi("License and NOTICE", "الرخصة وملف NOTICE"))])}
  </div>
  <div class="wrap fbottom">
    <span>© {year} Todi Digital Services · Apache-2.0</span>
    <span><a href="https://www.npmjs.com/package/@todiai/wasla">npm</a> · <a href="https://packagist.org/packages/todiai/wasla">Packagist</a> · <a href="https://pypi.org/project/todiai-wasla/">PyPI</a> · <a href="https://pkg.go.dev/github.com/TodiDigitalServices/wasla/server-go">pkg.go.dev</a></span>
  </div>
</footer>"""


def flat_docs() -> list[tuple]:
    """(url, (label en, ar), src, (title en, ar), desc, (group en, ar)) in sidebar order."""
    return [(url, label, src, title, desc, group) for group, items in DOCS_NAV for url, label, src, title, desc in items]


def sidebar(current: str) -> str:
    groups = []
    for group, items in DOCS_NAV:
        links = []
        for url, label, *_ in items:
            cur = ' class="on" aria-current="page"' if url == current else ""
            links.append(f'<li><a href="{url}"{cur}>{bi(*label)}</a></li>')
        groups.append(f'<div class="sb-group"><p class="sb-title">{bi(*group)}</p><ul>{"".join(links)}</ul></div>')
    mobile = f'<nav class="sb-mobile" aria-label="Main">{top_links(current)}</nav>'
    return (f'<aside class="sidebar" id="sidebar" aria-label="Documentation">{mobile}'
            f'<nav class="sb-nav" aria-label="Documentation">{"".join(groups)}</nav></aside>')


def read_content(src: str) -> str:
    path = CONTENT / src
    if not path.exists():
        print(f"warning: missing content/{src}")
        return "<p>[[This page is being written.||هذه الصفحة قيد الكتابة.]]</p>"
    return path.read_text(encoding="utf-8")


def docs_page(i: int, pages: list) -> str:
    url, label, src, title, desc, group = pages[i]
    body = transform(read_content(src))
    prev_p = pages[i - 1] if i > 0 else None
    next_p = pages[i + 1] if i + 1 < len(pages) else None
    pager = '<nav class="pager reveal" aria-label="Previous and next">'
    pager += (f'<a class="prev" href="{prev_p[0]}"><small>{bi("Previous", "السابق")}</small>'
              f'<span>{bi(*prev_p[1])}</span></a>' if prev_p else "<span></span>")
    pager += (f'<a class="next" href="{next_p[0]}"><small>{bi("Next", "التالي")}</small>'
              f'<span>{bi(*next_p[1])}</span></a>' if next_p else "<span></span>")
    pager += "</nav>"
    return f"""{head(f"{title[0]} · Wasla docs", f"{title[1]} · توثيق Wasla", desc, url)}
<body class="is-docs">
{header(url)}
<div class="docs-shell">
{sidebar(url)}
<main id="main" class="doc">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="/docs/">{bi("Docs", "التوثيق")}</a><span>/</span>{bi(*group)}</nav>
  <article class="doc-content">
    <h1>{bi(*title)}</h1>
{body}
  </article>
  <div class="doc-meta">
    <a href="{EDIT_BASE}{src}" class="edit">✎ {bi("Edit this page on GitHub", "عدّل هذه الصفحة على GitHub")}</a>
    <a href="{REPO}/issues/new/choose">{bi("Report a problem with this page", "أبلغ عن مشكلة في هذه الصفحة")}</a>
  </div>
  {pager}
</main>
<aside class="toc" aria-label="On this page"><div class="toc-inner"><p class="toc-title">{bi("On this page", "في هذه الصفحة")}</p><ul id="toc"></ul></div></aside>
</div>
{footer()}
</body>
</html>
"""


def marketing_page(url: str, src: str, title: str, title_ar: str, desc: str) -> str:
    body = transform(read_content(src))
    drawer = (f'<aside class="sidebar drawer-only" id="sidebar" aria-label="Menu">'
              f'<nav class="sb-mobile" aria-label="Main">{top_links(url)}</nav></aside>')
    cls = "is-home" if url == "/" else "is-page"
    return f"""{head(title, title_ar, desc, url, noindex=url == "/404.html")}
<body class="{cls}">
{header(url)}
{drawer}
<main id="main">
{body}
</main>
{footer()}
</body>
</html>
"""


def write(rel: str, text: str) -> None:
    path = SITE / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_og_image() -> None:
    """Draws assets/og.png once (needs Pillow). Skipped when the file exists or Pillow is missing."""
    out = SITE / "assets" / "og.png"
    if out.exists():
        return
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("note: Pillow not installed, assets/og.png not generated")
        return

    def font(size: int, bold: bool = True):
        for path in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else
                     "/System/Library/Fonts/Supplemental/Arial.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
        return ImageFont.load_default()

    img = Image.new("RGB", (1200, 630), "#f6f6f2")
    d = ImageDraw.Draw(img)
    for x in range(0, 1200, 26):
        for y in range(0, 630, 26):
            d.ellipse((x, y, x + 3, y + 3), fill="#e2e3dc")
    d.rounded_rectangle((90, 150, 230, 290), radius=34, fill="#2b4bea")
    d.line([(125, 224), (148, 247), (198, 192)], fill="white", width=16, joint="curve")
    d.text((262, 160), "Wasla", font=font(96), fill="#0c0f17")
    d.rounded_rectangle((88, 340, 760, 420), radius=40, fill="#c9f450")
    d.text((122, 352), "push notifications", font=font(50), fill="#121a05")
    d.text((90, 450), "One API for FCM, Huawei Push Kit and APNs.", font=font(38, False), fill="#535968")
    d.text((90, 510), "Flutter · Android · iOS · macOS · Node · PHP · Python · Go", font=font(30, False), fill="#535968")
    d.text((90, 72), "by Todi Digital Services", font=font(30), fill="#2441d0")
    img.save(out, optimize=True)


def main() -> None:
    pages = flat_docs()
    written = []
    for i, page in enumerate(pages):
        rel = page[0].strip("/") + "/index.html"
        write(rel, docs_page(i, pages))
        written.append(page[0])
    for url, src, title, title_ar, desc, out in MARKETING:
        write(out, marketing_page(url, src, title, title_ar, desc))
        if url != "/404.html":
            written.append(url)
    today = date.today().isoformat()
    urls = "".join(f"  <url><loc>{BASE_URL}{u}</loc><lastmod>{today}</lastmod></url>\n" for u in sorted(written))
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n'
                         f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {BASE_URL}/sitemap.xml\n")
    make_og_image()
    print(f"built {len(written) + 1} pages into {SITE}")


if __name__ == "__main__":
    main()
