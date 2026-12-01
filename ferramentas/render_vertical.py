#!/usr/bin/env python3
"""Gera Stories (JPEG 1080x1920) e Reels (MP4 1080x1920, H.264) do Marketing IA da iTease.

Uso: python3 render_vertical.py <arquivo.json> <pasta_saida>

JSON:
{
  "stories": [ {"data":"2026-11-26","horario":"09:00","tag":"Black Friday","titulo":"Amanhã é *Black Friday*",
                "texto":"Frase de apoio curta.","rodape":"itease.com.br"} ],
  "reels":   [ {"data":"2026-11-26","horario":"12:00","tag":"Golpes","legenda":"...","hashtags":["#a"],
                "cenas":[ {"titulo":"...","texto":"...","destaque":"texto mono opcional"} ] } ]
}
*texto entre asteriscos* fica em ciano.
"estilo" (story, reel ou cena): escuro | violeta | claro | gradiente | alerta (golpes). Sem estilo: rodízio
escuro → violeta → claro → gradiente; não repetir o mesmo fundo em itens seguidos. Saídas:
  <saida>/stories/<data>-<HHMM>.jpg
  <saida>/reels/<data>-reel.mp4  (+ <data>-reel-capa.jpg)
Requer: playwright (chromium), ffmpeg.
"""
import base64, html, json, os, re, subprocess, sys, tempfile
from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(AQUI, "..", "marca", "logo-branco.png")
LOGO_B64 = base64.b64encode(open(LOGO, "rb").read()).decode()
LOGO_PRETO_B64 = base64.b64encode(open(os.path.join(AQUI, "..", "marca", "logo-preto.png"), "rb").read()).decode()
ESTILOS = ["escuro", "violeta", "claro", "gradiente", "alerta", "midia", "magenta"]
MARCA = {"v": None}  # "midia" = iTease Mídia (@iteasemidia): só estilos midia/magenta, logo MÍDIA
RODIZIO = ["escuro", "violeta", "claro", "gradiente"]  # sem "estilo" no JSON: alterna nesta ordem


ICONES = {
 "escudo": '<path d="M12 2l8 3v6c0 5-3.4 9.4-8 11-4.6-1.6-8-6-8-11V5l8-3z" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/><path d="M8.5 12l2.5 2.5 4.5-5" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
 "cadeado": '<rect x="5" y="10.5" width="14" height="10" rx="2.5" fill="none" stroke="#fff" stroke-width="1.8"/><path d="M8 10.5V7.5a4 4 0 018 0v3" fill="none" stroke="#fff" stroke-width="1.8"/><circle cx="12" cy="15.5" r="1.6" fill="#fff"/>',
 "alerta": '<path d="M12 3l10 18H2L12 3z" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/><path d="M12 10v5" stroke="#fff" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="18" r="1.2" fill="#fff"/>',
 "backup": '<ellipse cx="12" cy="6" rx="7" ry="2.8" fill="none" stroke="#fff" stroke-width="1.8"/><path d="M5 6v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6M5 12v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-6" fill="none" stroke="#fff" stroke-width="1.8"/>',
 "chave": '<circle cx="8" cy="12" r="4" fill="none" stroke="#fff" stroke-width="1.8"/><path d="M12 12h9M18 12v3M21 12v2" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>',
 "email": '<rect x="3" y="5.5" width="18" height="13" rx="2.5" fill="none" stroke="#fff" stroke-width="1.8"/><path d="M4 7l8 6 8-6" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/>',
 "telefone": '<path d="M6.5 3.5h3l1.5 4-2 1.3a10 10 0 005.2 5.2l1.3-2 4 1.5v3a2 2 0 01-2.2 2A16 16 0 014.5 5.7a2 2 0 012-2.2z" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/>',
 "calendario": '<rect x="3.5" y="5" width="17" height="15" rx="2.5" fill="none" stroke="#fff" stroke-width="1.8"/><path d="M3.5 10h17M8 3v4M16 3v4" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>',
 "ia": '<rect x="6" y="6" width="12" height="12" rx="2.5" fill="none" stroke="#fff" stroke-width="1.8"/><path d="M9 2.5v3M15 2.5v3M9 18.5v3M15 18.5v3M2.5 9h3M2.5 15h3M18.5 9h3M18.5 15h3" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><path d="M12 9l.9 2.1L15 12l-2.1.9L12 15l-.9-2.1L9 12l2.1-.9z" fill="#fff"/>',
 "dinheiro": '<rect x="2.5" y="6" width="19" height="12" rx="2.5" fill="none" stroke="#fff" stroke-width="1.8"/><circle cx="12" cy="12" r="3" fill="none" stroke="#fff" stroke-width="1.8"/>',
}
FORMATOS = ["padrao", "central", "cartao", "pergunta", "tecla", "lista", "carimbo", "icone"]

CSS = """
*{box-sizing:border-box}body{margin:0}
.v{width:1080px;height:1920px;position:relative;overflow:hidden;font-family:Inter,sans-serif;color:#EEF2FA;
 background:radial-gradient(900px 800px at 0% 0%,rgba(34,211,238,.28),transparent 62%),
 radial-gradient(1000px 900px at 100% 100%,rgba(139,92,246,.32),transparent 62%),
 repeating-linear-gradient(90deg,rgba(148,163,184,.07) 0 2px,transparent 2px 108px),
 repeating-linear-gradient(0deg,rgba(148,163,184,.05) 0 2px,transparent 2px 108px),#0B1020}
.v.e-violeta{background:radial-gradient(1000px 900px at 100% 0%,rgba(139,92,246,.60),transparent 62%),
 radial-gradient(900px 800px at 0% 100%,rgba(34,211,238,.24),transparent 62%),
 repeating-radial-gradient(circle at 50% 50%,rgba(255,255,255,.035) 0 2px,transparent 2px 54px),#160E33}
.v.e-alerta{background:radial-gradient(1000px 800px at 100% 0%,rgba(251,146,60,.34),transparent 62%),
 radial-gradient(900px 800px at 0% 100%,rgba(139,92,246,.22),transparent 62%),
 repeating-linear-gradient(135deg,rgba(251,146,60,.06) 0 22px,transparent 22px 64px),#0B1020}
.v.e-claro{color:#0B1020;background:radial-gradient(900px 800px at 100% 0%,rgba(34,211,238,.22),transparent 62%),
 radial-gradient(1000px 900px at 0% 100%,rgba(139,92,246,.18),transparent 62%),
 repeating-linear-gradient(90deg,rgba(11,16,32,.05) 0 2px,transparent 2px 108px),
 repeating-linear-gradient(0deg,rgba(11,16,32,.04) 0 2px,transparent 2px 108px),#F4F7FC}
.v.e-gradiente{color:#0B1020;background:radial-gradient(900px 800px at 88% 6%,rgba(255,255,255,.30),transparent 60%),
 repeating-linear-gradient(90deg,rgba(11,16,32,.07) 0 2px,transparent 2px 108px),
 repeating-linear-gradient(0deg,rgba(11,16,32,.05) 0 2px,transparent 2px 108px),linear-gradient(150deg,#22D3EE 0%,#8B5CF6 100%)}
.top{position:absolute;left:90px;right:90px;top:200px;display:flex;justify-content:space-between;align-items:center}
.tg{font-family:"DejaVu Sans Mono",monospace;font-size:34px;letter-spacing:6px;color:#22D3EE;text-transform:uppercase}
.top img{height:54px}
.bd{position:absolute;left:90px;right:90px;top:420px;bottom:420px;display:flex;flex-direction:column;justify-content:center}
.bar{width:170px;height:12px;border-radius:6px;background:linear-gradient(90deg,#22D3EE,#8B5CF6);margin-bottom:64px}
h1{font-family:"Inter Display",Inter,sans-serif;font-weight:800;font-size:120px;line-height:1.02;letter-spacing:-3px;margin:0}
h1 em{font-style:normal;color:#22D3EE}
.tx{font-size:52px;line-height:1.35;color:#B8C3DA;margin-top:56px}
.tx em{font-style:normal;color:#EEF2FA;font-weight:700}
.dq{margin-top:64px;font-family:"DejaVu Sans Mono",monospace;font-size:46px;color:#EEF2FA;background:rgba(18,26,46,.92);
 border:3px solid #243150;border-radius:30px;padding:36px 44px;word-break:normal;overflow-wrap:anywhere}
.dq em{font-style:normal;color:#FB923C}
.ft{position:absolute;left:90px;right:90px;bottom:300px;font-family:"DejaVu Sans Mono",monospace;font-size:34px;color:#9AA6C1;display:flex;justify-content:space-between}
.ft b{color:#EEF2FA;font-weight:400}
.pg{position:absolute;left:90px;right:90px;bottom:240px;height:8px;border-radius:4px;background:rgba(148,163,184,.18)}
.pg i{display:block;height:8px;border-radius:4px;background:linear-gradient(90deg,#22D3EE,#8B5CF6)}
.e-violeta .tg{color:#C4B5FD}.e-violeta .dq{background:rgba(30,20,66,.92);border-color:#3B2B78}
.e-alerta .tg,.e-alerta h1 em{color:#FB923C}.e-alerta .bar{background:linear-gradient(90deg,#FB923C,#8B5CF6)}
.e-claro .tg,.e-claro h1 em{color:#0891B2}.e-claro .tx{color:#3B4763}.e-claro .tx em{color:#0B1020}
.e-claro .ft{color:#5B6785}.e-claro .ft b{color:#0B1020}.e-claro .dq{background:#FFFFFF;border-color:#D5DEEE;color:#1E293B}
.e-claro .pg{background:rgba(11,16,32,.10)}
.e-gradiente .tg{color:#0B1020}.e-gradiente h1 em{color:#22D3EE;background:#0B1020;padding:0 16px;border-radius:16px;
 -webkit-box-decoration-break:clone;box-decoration-break:clone}
.e-gradiente .tx{color:#13203B}.e-gradiente .tx em{color:#0B1020}.e-gradiente .bar{background:#0B1020}
.e-gradiente .ft{color:#1B2440}.e-gradiente .ft b{color:#0B1020}
.e-gradiente .dq{background:rgba(11,16,32,.90);border-color:rgba(11,16,32,.9);color:#EEF2FA}
.e-gradiente .pg{background:rgba(11,16,32,.18)}.e-gradiente .pg i{background:#0B1020}


/* ===== TEMAS DE REEL — cada Reel com identidade própria (pedido do Robert 30/11) ===== */
.v.t-neon{background:radial-gradient(900px 760px at 100% 0%,rgba(255,107,53,.40),transparent 60%),
 radial-gradient(900px 800px at 0% 100%,rgba(236,72,153,.30),transparent 62%),
 repeating-linear-gradient(0deg,rgba(255,255,255,.035) 0 2px,transparent 2px 7px),#07070C;color:#FFFFFF}
.v.t-neon h1{text-transform:uppercase;font-weight:900;letter-spacing:-2px;font-size:112px}
.v.t-neon h1 em{color:#FF6B35}.v.t-neon .tg{color:#FF6B35}.v.t-neon .tx{color:#D6D3E0}.v.t-neon .tx em{color:#FFFFFF}
.v.t-neon .bar{background:linear-gradient(90deg,#FF6B35,#EC4899)}.v.t-neon .pg i{background:linear-gradient(90deg,#FF6B35,#EC4899)}
.v.t-neon .dq{background:rgba(255,107,53,.12);border-color:#FF6B35;color:#FFFFFF}
.v.t-neon .ico{background:linear-gradient(150deg,#FF6B35,#EC4899)!important}
.v.t-neon .stamp{border-color:#FF6B35;color:#FF6B35}.v.t-neon .card{background:rgba(255,255,255,.06);border-color:rgba(255,107,53,.5)}
.v.t-neon .stk{background:#FF6B35!important;color:#07070C}.v.t-neon .ck{background:#FF6B35}
.v.t-neon .it{background:rgba(255,255,255,.05);border-color:rgba(255,107,53,.35)}
.v.t-papel{background:repeating-linear-gradient(0deg,rgba(31,26,20,.06) 0 2px,transparent 2px 72px),
 radial-gradient(900px 700px at 100% 0%,rgba(255,216,77,.35),transparent 60%),#F7F1E3;color:#1F1A14}
.v.t-papel h1{font-family:Lora,"DejaVu Serif",serif;font-weight:700;letter-spacing:-1px;font-size:118px}
.v.t-papel h1 em{color:#1F1A14;background:linear-gradient(transparent 58%,#FFD84D 58%,#FFD84D 92%,transparent 92%)}
.v.t-papel .tg{color:#B45309}.v.t-papel .tx{color:#4A4034;font-family:Lora,serif}.v.t-papel .tx em{color:#1F1A14}
.v.t-papel .bar{background:#1F1A14;height:8px}.v.t-papel .ft{color:#7A6E5E}.v.t-papel .ft b{color:#1F1A14}
.v.t-papel .pg{background:rgba(31,26,20,.12)}.v.t-papel .pg i{background:#1F1A14}
.v.t-papel .dq{background:#FFFFFF;border:3px dashed #1F1A14;color:#1F1A14}
.v.t-papel .ico{background:#1F1A14!important;box-shadow:none}.v.t-papel .stamp{border-color:#B91C1C;color:#B91C1C}
.v.t-papel .card{background:#FFFFFF;border:3px solid #1F1A14;box-shadow:16px 16px 0 #1F1A14;color:#1F1A14}
.v.t-papel .card .tx{color:#4A4034}.v.t-papel .stk{background:#FFD84D!important;color:#1F1A14}
.v.t-papel .it{background:#FFFFFF;border:3px solid #1F1A14;color:#1F1A14}.v.t-papel .ck{background:#1F1A14;color:#FFD84D}
.v.t-papel .op{border-color:#1F1A14!important;background:#FFFFFF!important;color:#1F1A14}.v.t-papel .op b{color:#B45309!important}
.v.t-papel .qq{color:rgba(31,26,20,.08)!important}

/* ===== FORMATOS (layouts) — pedido do Robert 30/11: variar fundo E formato ===== */
.f-central .bd{align-items:center;text-align:center}.f-central .bar{margin:0 auto 64px}
.f-central h1{font-size:132px}.f-central .tx{max-width:860px}
.f-cartao .bd{top:380px;bottom:400px}
.f-cartao .card{background:rgba(255,255,255,.08);border:3px solid rgba(255,255,255,.16);border-radius:56px;padding:90px 76px;
 box-shadow:0 40px 120px rgba(0,0,0,.35);position:relative}
.e-claro.f-cartao .card,.e-gradiente.f-cartao .card{background:#FFFFFF;border-color:rgba(11,16,32,.08);color:#0B1020}
.e-gradiente.f-cartao .card .tx{color:#3B4763}.e-gradiente.f-cartao .card h1 em{background:none;color:#7C3AED;padding:0}
.f-cartao .stk{position:absolute;top:-46px;right:56px;transform:rotate(6deg);background:#22D3EE;color:#0B1020;
 font:800 38px/1 Inter,sans-serif;letter-spacing:3px;padding:20px 34px;border-radius:20px;box-shadow:0 12px 30px rgba(0,0,0,.25)}
.e-alerta.f-cartao .stk{background:#FB923C}.e-violeta.f-cartao .stk{background:#C4B5FD}
.f-cartao h1{font-size:104px}.f-cartao .bar{display:none}
.f-pergunta .qq{position:absolute;right:-60px;top:330px;font:900 1100px/1 Inter,sans-serif;color:rgba(255,255,255,.07)}
.e-claro.f-pergunta .qq,.e-gradiente.f-pergunta .qq{color:rgba(11,16,32,.07)}
.f-pergunta .ops{display:flex;flex-direction:column;gap:26px;margin-top:60px}
.f-pergunta .op{font-size:48px;font-weight:700;padding:30px 40px;border-radius:999px;border:3px solid rgba(255,255,255,.35);background:rgba(255,255,255,.06)}
.e-claro.f-pergunta .op,.e-gradiente.f-pergunta .op{border-color:rgba(11,16,32,.25);background:rgba(255,255,255,.55)}
.f-pergunta .op b{display:inline-block;width:64px;color:#22D3EE}.e-claro.f-pergunta .op b,.e-gradiente.f-pergunta .op b{color:#7C3AED}
.f-tecla .bd{align-items:center;text-align:center}.f-tecla .bar{margin:0 auto 64px}.f-tecla h1{font-size:104px}
.f-tecla .keys{display:flex;gap:28px;align-items:center;justify-content:center;flex-wrap:wrap;margin-top:90px}
.f-tecla .key{min-width:190px;height:190px;padding:0 44px;border-radius:40px;display:flex;align-items:center;justify-content:center;
 font:800 76px/1 Inter,sans-serif;color:#0B1020;background:linear-gradient(180deg,#FFFFFF,#DCE3F0);
 box-shadow:0 18px 0 #8C99B5,0 34px 60px rgba(0,0,0,.35)}
.f-tecla .plus{font:800 76px/1 Inter,sans-serif;opacity:.7}
.f-tecla .tx{margin-top:96px;max-width:860px}
.f-lista .bd{top:400px;bottom:380px}.f-lista h1{font-size:96px}.f-lista .bar{margin-bottom:44px}.f-lista .it{display:flex;gap:28px;align-items:center;font-size:44px;line-height:1.25;margin-top:24px;
 padding:24px 32px;border-radius:30px;background:rgba(255,255,255,.07);border:2px solid rgba(255,255,255,.12)}
.e-claro.f-lista .it,.e-gradiente.f-lista .it{background:rgba(255,255,255,.7);border-color:rgba(11,16,32,.08);color:#0B1020}
.f-lista .ck{flex:none;width:58px;height:58px;border-radius:16px;background:#22D3EE;color:#0B1020;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:40px}
.e-alerta.f-lista .ck{background:#FB923C}
.f-carimbo .stamp{position:absolute;right:80px;top:430px;transform:rotate(-10deg);border:12px solid #FB923C;color:#FB923C;
 font:900 104px/1 Inter,sans-serif;letter-spacing:10px;padding:26px 46px;border-radius:30px;opacity:.95}
.f-carimbo .bd{top:720px}
.f-icone .ico{width:300px;height:300px;border-radius:80px;display:flex;align-items:center;justify-content:center;margin-bottom:70px;
 background:linear-gradient(150deg,#22D3EE,#8B5CF6);box-shadow:0 30px 80px rgba(34,211,238,.25)}
.e-gradiente.f-icone .ico{background:#0B1020}.e-alerta.f-icone .ico{background:linear-gradient(150deg,#FB923C,#8B5CF6)}
.f-icone .ico svg{width:170px;height:170px}.f-icone .bar{display:none}
/* ===== MARCA iTease MÍDIA (@iteasemidia) — estilos midia (roxo escuro + brilhos rosa) e magenta (rosa → roxo) ===== */
.v.e-midia{color:#FFFFFF;background:radial-gradient(1000px 900px at 100% 0%,rgba(236,72,153,.45),transparent 62%),
 radial-gradient(950px 850px at 0% 100%,rgba(168,85,247,.40),transparent 62%),
 radial-gradient(circle at 18% 22%,rgba(255,255,255,.55) 0 2px,transparent 3px),radial-gradient(circle at 78% 58%,rgba(255,255,255,.4) 0 2px,transparent 3px),
 radial-gradient(circle at 36% 84%,rgba(255,255,255,.35) 0 2px,transparent 3px),#1A0830}
.v.e-magenta{color:#FFFFFF;background:radial-gradient(900px 800px at 0% 0%,rgba(251,146,60,.55),transparent 60%),
 radial-gradient(1100px 950px at 100% 100%,rgba(124,58,237,.75),transparent 62%),linear-gradient(150deg,#FF4FA3 0%,#D946EF 48%,#7C3AED 100%)}
.e-midia .tg{color:#FF7AC0}.e-midia h1 em{color:#FF4FA3}.e-midia .tx{color:#E9D5FF}.e-midia .tx em{color:#FFFFFF}
.e-midia .bar,.e-midia .pg i{background:linear-gradient(90deg,#FF4FA3,#A855F7)}.e-midia .ft{color:#D8B4FE}.e-midia .ft b{color:#FFFFFF}
.e-midia .dq{background:rgba(42,17,70,.92);border-color:#5B2A86}.e-midia .ck,.e-midia .stk{background:#FF4FA3!important;color:#FFFFFF}
.e-midia .op b{color:#FF4FA3!important}.e-midia .ico{background:linear-gradient(150deg,#FF4FA3,#A855F7)!important}
.e-midia .stamp{border-color:#FF4FA3;color:#FF4FA3}
.e-magenta .tg{color:#FFFFFF}.e-magenta h1{line-height:1.24}.e-magenta h1 em{color:#FF7AC0;background:#1A0830;padding:0 16px;border-radius:16px;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.e-magenta .tx{color:#FFF1F8}.e-magenta .tx em{color:#FFFFFF}.e-magenta .bar,.e-magenta .pg i{background:#1A0830}
.e-magenta .ft{color:#FFE4F2}.e-magenta .ft b{color:#FFFFFF}.e-magenta .pg{background:rgba(26,8,48,.25)}
.e-magenta .dq{background:rgba(26,8,48,.88);border-color:rgba(26,8,48,.9);color:#FFFFFF}
.e-magenta .ck,.e-magenta .stk{background:#1A0830!important;color:#FFFFFF}.e-magenta .op{border-color:rgba(26,8,48,.4)!important;background:rgba(26,8,48,.18)!important}
.e-magenta .op b{color:#1A0830!important}.e-magenta .ico{background:#1A0830!important}.e-magenta .stamp{border-color:#1A0830;color:#1A0830}
.e-magenta .card,.e-midia .card{background:rgba(26,8,48,.80)!important;border-color:rgba(255,255,255,.18)!important;color:#FFFFFF!important}
.e-magenta .card h1 em{background:none;color:#FF7AC0;padding:0}.e-magenta .card .tx,.e-midia .card .tx{color:#F5E8FF!important}
.e-magenta .it,.e-midia .it{background:rgba(26,8,48,.55)!important;border-color:rgba(255,255,255,.18)!important;color:#FFFFFF!important}
.e-magenta .qq,.e-midia .qq{color:rgba(255,255,255,.08)!important}
.lgm{display:inline-flex;flex-direction:column;align-items:center;gap:12px}
.lgm b{background:#1A0830;color:#FFFFFF;font:800 26px/1 Inter,sans-serif;letter-spacing:7px;padding:10px 22px 9px;border-radius:999px;border:2px solid rgba(255,255,255,.3)}
"""

def fmt(s):
    s = html.escape(s or "")
    return re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s).replace("\n", "<br>")

def page(tag, titulo, texto, destaque=None, rodape="@iteasesolucoes", progresso=None, estilo="escuro", formato="padrao", extra=None, tema=None):
    if estilo not in ESTILOS: estilo = "escuro"
    if tema not in ("neon", "papel"): tema = None
    if formato not in FORMATOS: formato = "padrao"
    extra = extra or {}
    logo = LOGO_PRETO_B64 if (tema == "papel" or (not tema and estilo in ("claro", "gradiente"))) else LOGO_B64
    if tema: estilo = "escuro"
    midia = MARCA["v"] == "midia"
    if midia:
        tema = None
        if estilo not in ("midia", "magenta"): estilo = "magenta" if estilo in ("claro", "gradiente") else "midia"
        if rodape in (None, "", "@iteasesolucoes", "itease.com.br"): rodape = "@iteasemidia"
    pg = f'<div class="pg"><i style="width:{progresso*100:.1f}%"></i></div>' if progresso is not None else ""
    dq = f'<div class="dq">{fmt(destaque)}</div>' if destaque else ""
    tx = f'<div class="tx">{fmt(texto)}</div>' if texto else ""
    h1 = f"<h1>{fmt(titulo)}</h1>"
    pre, body, post = "", "", ""
    if formato == "cartao":
        stk = f'<div class="stk">{html.escape((extra.get("selo") or "DICA").upper())}</div>'
        body = f'<div class="card">{stk}{h1}{tx}{dq}</div>'
    elif formato == "pergunta":
        pre = '<div class="qq">?</div>'
        ops = extra.get("opcoes") or []
        opsh = "".join(f'<div class="op"><b>{chr(65+i)}</b>{fmt(o)}</div>' for i, o in enumerate(ops))
        body = f'<div class="bar"></div>{h1}{tx}' + (f'<div class="ops">{opsh}</div>' if opsh else "") + dq
    elif formato == "tecla":
        teclas = [t.strip() for t in (extra.get("teclas") or destaque or "").split("+") if t.strip()]
        keys = '<span class="plus">+</span>'.join(f'<span class="key">{html.escape(t)}</span>' for t in teclas)
        body = f'<div class="bar"></div>{h1}<div class="keys">{keys}</div>{tx}'
    elif formato == "lista":
        itens = extra.get("itens") or [l for l in (texto or "").split("\n") if l.strip()]
        lis = "".join(f'<div class="it"><span class="ck">✓</span><span>{fmt(i)}</span></div>' for i in itens)
        body = f'<div class="bar"></div>{h1}{lis}{dq}'
    elif formato == "carimbo":
        pre = f'<div class="stamp">{html.escape((extra.get("selo") or "GOLPE").upper())}</div>'
        body = f'<div class="bar"></div>{h1}{tx}{dq}'
    elif formato == "icone":
        ico = ICONES.get(extra.get("icone") or "escudo", ICONES["escudo"])
        body = f'<div class="ico"><svg viewBox="0 0 24 24">{ico}</svg></div>{h1}{tx}{dq}'
    else:
        body = f'<div class="bar"></div>{h1}{tx}{dq}'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="v e-{estilo} f-{formato}{(" t-"+tema) if tema else ""}">{pre}<div class="top"><span class="tg">// {html.escape(tag or 'iTease')}</span>
{('<span class="lgm"><img src="data:image/png;base64,'+LOGO_B64+'"><b>MÍDIA</b></span>') if midia else ('<img src="data:image/png;base64,'+logo+'">')}</div>
<div class="bd">{body}</div>
<div class="ft"><span>{html.escape(rodape)}</span><b>{"marketing com IA" if midia else "iTease · TI para empresas"}</b></div>{pg}</div></body></html>"""

def shot(pw_page, doc, out, fmt_="jpeg"):
    pw_page.set_content(doc, wait_until="load")
    pw_page.screenshot(path=out, type=fmt_, quality=92 if fmt_ == "jpeg" else None, clip={"x":0,"y":0,"width":1080,"height":1920})

def main():
    src, out = sys.argv[1], sys.argv[2]
    d = json.load(open(src))
    MARCA["v"] = d.get("marca")
    if MARCA["v"] == "midia": RODIZIO[:] = ["midia", "magenta"]
    os.makedirs(os.path.join(out, "stories"), exist_ok=True)
    os.makedirs(os.path.join(out, "reels"), exist_ok=True)
    feitos = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width":1080,"height":1920})
        for k, s in enumerate(d.get("stories", [])):
            f = os.path.join(out, "stories", f"{s['data']}-{s['horario'].replace(':','')}.jpg")
            est = s.get("estilo") or RODIZIO[k % len(RODIZIO)]
            fm = s.get("formato") or FORMATOS[k % 4]
            shot(pg, page(s.get("tag"), s["titulo"], s.get("texto"), s.get("destaque"), s.get("rodape","@iteasesolucoes"), estilo=est, formato=fm, extra=s), f)
            feitos.append(f)
        for r in d.get("reels", []):
            tmp = tempfile.mkdtemp()
            cenas = r["cenas"]; n = len(cenas); pngs = []
            ests = [c.get("estilo") or r.get("estilo") or RODIZIO[i % len(RODIZIO)] for i, c in enumerate(cenas)]
            for i, c in enumerate(cenas):
                f = os.path.join(tmp, f"c{i:02d}.png")
                shot(pg, page(r.get("tag"), c["titulo"], c.get("texto"), c.get("destaque"), progresso=(i+1)/n, estilo=ests[i], formato=c.get("formato","padrao"), extra=c, tema=r.get("tema")), f, "png")
                pngs.append(f)
            capa = os.path.join(out, "reels", f"{r['data']}-reel-capa.jpg")
            shot(pg, page(r.get("tag"), cenas[0]["titulo"], cenas[0].get("texto"), cenas[0].get("destaque"), estilo=ests[0], formato=cenas[0].get("formato","padrao"), extra=cenas[0], tema=r.get("tema")), capa)
            dur, fade, fps = float(r.get("segundos_por_cena", 5.5)), 0.6, 30
            ins, filt = [], []
            for i, f in enumerate(pngs):
                ins += ["-loop", "1", "-t", f"{dur}", "-i", f]
                frames = int(dur*fps)
                filt.append(f"[{i}:v]scale=1188:2112,zoompan=z='min(zoom+0.0009,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={fps},setsar=1,format=yuv420p[v{i}]")
            last = "v0"; off = dur - fade
            for i in range(1, n):
                filt.append(f"[{last}][v{i}]xfade=transition=fade:duration={fade}:offset={off:.2f}[x{i}]")
                last = f"x{i}"; off += dur - fade
            total = dur*n - fade*(n-1)
            mp4 = os.path.join(out, "reels", f"{r['data']}-reel.mp4")
            cmd = ["ffmpeg","-y","-loglevel","error"] + ins + ["-f","lavfi","-t",f"{total:.2f}","-i","anullsrc=r=44100:cl=stereo",
                   "-filter_complex",";".join(filt),"-map",f"[{last}]","-map",f"{n}:a","-c:v","libx264","-preset","veryfast","-crf","21",
                   "-pix_fmt","yuv420p","-c:a","aac","-b:a","96k","-shortest","-movflags","+faststart",mp4]
            subprocess.run(cmd, check=True)
            feitos += [mp4, capa]
        b.close()
    print("\n".join(feitos))

if __name__ == "__main__":
    main()
