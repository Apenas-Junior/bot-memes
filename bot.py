import json, os, re, time
import requests
from bs4 import BeautifulSoup

WEBHOOK = os.environ["WEBHOOK"]
CANAIS = ["ShitpostersUnion", "Brasileiro_Memes"]
ESTADO = "enviados.json"
LIMITE = 10 * 1024 * 1024  # limite de upload do Discord sem boost
PRIMEIRA_VEZ = 5           # posts por canal na estreia
PROPAGANDA = re.compile(
    r"\b(bet|bets|cassino|tigrinho|aposta\w*|cupom|oferta|desconto|promo\w*|"
    r"publi|publicidade|shopee|b[oô]nus)\b", re.I)


def e_propaganda(msg, texto):
    if PROPAGANDA.search(texto) or msg.select_one(".tgme_widget_message_inline_button"):
        return True
    for a in msg.select(".tgme_widget_message_text a"):
        href = a.get("href", "")
        proprio = any(f"t.me/{c}".lower() in href.lower() for c in CANAIS)
        if href.startswith("http") and not proprio:
            return True
    return False


def midias(msg):
    urls = []
    for foto in msg.select(".tgme_widget_message_photo_wrap"):
        achou = re.search(r"background-image:url\('(.+?)'\)", foto.get("style", ""))
        if achou:
            urls.append((achou.group(1), "jpg"))
    for video in msg.select("video[src]"):
        urls.append((video["src"], "mp4"))
    return list(dict.fromkeys(urls))[:10]  # remove repetidos, mantendo a ordem


def discord(**kwargs):
    for _ in range(3):
        r = requests.post(WEBHOOK, timeout=60, **kwargs)
        if r.status_code != 429:  # 429 = enviando rápido demais
            break
        time.sleep(float(r.json().get("retry_after", 5)) + 1)
    if not r.ok:
        # não imprime a URL, para o webhook não vazar no log
        raise SystemExit(f"Discord recusou o envio: {r.status_code} {r.text[:200]}")
    time.sleep(2)


def enviar(post, msg):
    link = f"https://t.me/{post}"
    arquivos = {}
    for i, (url, ext) in enumerate(midias(msg)):
        dados = requests.get(url, timeout=60)
        dados.raise_for_status()
        total = sum(len(a[1]) for a in arquivos.values()) + len(dados.content)
        if total <= LIMITE:
            arquivos[f"files[{i}]"] = (f"meme{i}.{ext}", dados.content)

    if arquivos:
        discord(files=arquivos)
    elif msg.select_one(".tgme_widget_message_video_player"):
        discord(json={"content": f"Vídeo (abrir no Telegram): {link}"})


try:
    with open(ESTADO) as f:
        enviados = json.load(f)
except FileNotFoundError:
    enviados = {}

for canal in CANAIS:
    r = requests.get(f"https://t.me/s/{canal}", timeout=30)
    r.raise_for_status()
    msgs = BeautifulSoup(r.text, "html.parser").select(".tgme_widget_message[data-post]")
    if not msgs:
        print(f"{canal}: nenhum post encontrado (sem prévia?)")
        continue

    ultimo = enviados.get(canal)
    numero = lambda m: int(m["data-post"].split("/")[-1])
    novos = [m for m in msgs if ultimo is None or numero(m) > ultimo]
    if ultimo is None:
        novos = novos[-PRIMEIRA_VEZ:]

    for m in novos:
        caixa = m.select_one(".tgme_widget_message_text")
        texto = caixa.get_text(" ") if caixa else ""
        if not e_propaganda(m, texto):
            enviar(m["data-post"], m)
        enviados[canal] = numero(m)
        with open(ESTADO, "w") as f:
            json.dump(enviados, f)

    print(f"{canal}: {len(novos)} posts novos verificados")
