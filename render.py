"""Markdown rendering and the HTML export."""
import html
import re

def _inline(line):
    """Bold, links and code spans of an already escaped line."""
    codes = []

    def keep(match):
        codes.append(match[1])
        return f"\x00{len(codes) - 1}\x00"

    line = re.sub(r"`([^`\n]+)`", keep, line)
    line = re.sub(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', line)
    line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
    return re.sub("\x00(\\d+)\x00", lambda m: f"<code>{codes[int(m[1])]}</code>", line)


def markup(text):
    """The agent's Markdown as page HTML."""
    out, code = [], None

    def block(lines):
        body = html.escape("\n".join(lines))
        return f'<pre dir="ltr"><code>{body}</code></pre>'

    for line in str(text).replace("\x00", "").split("\n"):
        if line.lstrip().startswith("```"):
            if code is None:
                code = []
            else:
                out.append(block(code))
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        line = html.escape(line)
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.*)$", line)
        if heading:
            title = _inline(heading[1].replace("**", ""))
            out.append(f'<h3 dir="auto">{title}</h3>')
            continue
        line = _inline(re.sub(r"^(\s*)[-*]\s+", r"\1• ", line))
        out.append(f'<div class="line" dir="auto">{line}</div>' if line.strip() else '<div class="gap"></div>')
    if code is not None:
        out.append(block(code))
    return "".join(out)


PAGE_STYLE = """
:root{--bg:#100d20;--card:#19152f;--line:#322c56;--text:#f0edff;--muted:#aea8d0;--code:#0b0918;--accent:#ab9aff;--spine:#08061a}
:root[data-theme=light]{--bg:#f6f6fd;--card:#fff;--line:#d9d7ee;--text:#17132f;--muted:#55506f;--code:#efeefa;--accent:#4a2bd4;--spine:#1d1250}
*{box-sizing:border-box}
body{margin:0;color:var(--text);font:15px/1.8 Vazirmatn,"Segoe UI",Tahoma,sans-serif;background:var(--bg)}
header{padding:48px max(16px,calc(50% - 380px)) 28px;color:#efecff;background:var(--spine)}
header h1{margin:0;font-size:48px;font-weight:900;letter-spacing:-.04em;line-height:1.1}header p{margin:8px 0 0;opacity:.8}
main{max-width:792px;margin:0 auto;padding:0 16px 60px}
.bar{position:sticky;top:0;z-index:2;display:flex;gap:8px;padding:12px 0;background:var(--bg);border-bottom:1px solid var(--line)}
.bar input,.bar button{font:inherit;color:var(--text);background:var(--card);border:1px solid var(--line);border-radius:4px;padding:8px 14px}
.bar input{flex:1;min-width:0}.bar button{cursor:pointer}
nav{display:flex;flex-direction:column;margin-top:16px}
nav a{color:var(--accent);text-decoration:none;border-bottom:1px solid var(--line);padding:6px 0}
h2{margin:44px 0 12px;font-size:22px;font-weight:900;border-bottom:2px solid var(--text);padding-bottom:8px}h2 small{color:var(--muted);font-weight:400;font-size:13px;margin:0 10px}
.msg{margin:16px 0}.msg[hidden]{display:none}
.who{font-size:12px;color:var(--muted);margin-bottom:4px}
.bubble{overflow-wrap:anywhere;min-width:0}
.user,.agent{width:fit-content;max-width:88%;padding:12px 16px;border:1px solid var(--line);border-radius:16px}
.user{margin-left:auto;border-bottom-right-radius:4px;background:color-mix(in srgb,var(--accent) 14%,var(--card));border-color:color-mix(in srgb,var(--accent) 48%,transparent)}
.agent{background:var(--card);border-bottom-left-radius:4px}
.user .bubble{font-size:19px;font-weight:800;line-height:1.6}
.system{text-align:center;color:var(--muted);font-size:13px}
.line{white-space:pre-wrap;unicode-bidi:plaintext;text-align:start}.gap{height:10px}
h3{margin:14px 0 4px;font-size:17px;font-weight:900}
a{color:var(--accent)}
code{font-family:ui-monospace,Consolas,Vazirmatn,monospace;font-size:13px;background:var(--code);padding:1px 5px;border-radius:3px}
pre{position:relative;background:var(--code);color:var(--text);border-inline-start:3px solid var(--accent);border-radius:4px;padding:36px 16px 12px;overflow-x:auto;text-align:left}
pre code{background:none;padding:0}
.copy{position:absolute;top:6px;right:8px;font-size:11px;color:var(--muted);background:none;border:1px solid var(--line);border-radius:4px;cursor:pointer}
footer{margin-top:36px;color:var(--muted);font-size:12px}
"""

PAGE_SCRIPT = """
document.querySelectorAll('time').forEach(t=>t.textContent=new Date(t.dataset.ts*1000).toLocaleString());
document.getElementById('theme').onclick=()=>{const r=document.documentElement;r.dataset.theme=r.dataset.theme==='light'?'dark':'light'};
document.getElementById('search').oninput=e=>{const q=e.target.value.toLowerCase();
document.querySelectorAll('.msg').forEach(m=>m.hidden=!m.textContent.toLowerCase().includes(q))};
document.querySelectorAll('pre').forEach(p=>{const b=document.createElement('button');b.textContent='Copy';b.className='copy';
b.onclick=()=>navigator.clipboard.writeText(p.querySelector('code').textContent).then(()=>b.textContent='Copied');p.appendChild(b)});
"""

_WHO = {"user": "You", "agent": "Flaude", "system": "System"}


def page(name, conversations):
    """``conversations`` is a list of (chat, messages)."""
    total = sum(len(rows) for _, rows in conversations)
    index, body = [], []
    for chat, rows in conversations:
        title = html.escape(chat["title"] or "(empty)")
        index.append(f'<a href="#c{chat["id"]}" dir="auto">#{chat["id"]} {title}</a>')
        body.append(f'<h2 id="c{chat["id"]}" dir="auto">{title}'
                    f'<small>{html.escape(chat["project"])} · {html.escape(chat["env"])}</small></h2>')
        for row in rows:
            role = row["role"] if row["role"] in _WHO else "system"
            body.append(f'<div class="msg {role}"><div class="who">{_WHO[role]} · '
                        f'<time data-ts="{int(row["ts"])}"></time></div>'
                        f'<div class="bubble">{markup(row["text"])}</div></div>')
    nav = f'<nav>{"".join(index)}</nav>' if len(conversations) > 1 else ""
    return ('<!doctype html><html data-theme="dark"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Flaude · {html.escape(name)}</title>'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;700&display=swap"><style>{PAGE_STYLE}</style></head><body>'
            f'<header><h1>Flaude</h1><p>Account: {html.escape(name)} · '
            f'{len(conversations)} conversations · {total} messages</p></header><main>'
            '<div class="bar"><input id="search" type="search" placeholder="Search messages…" dir="auto">'
            f'<button id="theme" type="button">Theme</button></div>{nav}{"".join(body)}'
            f'<footer>Exported by Flaude</footer></main><script>{PAGE_SCRIPT}</script></body></html>')
