#!/usr/bin/env python3
"""Notificações do Claude Code por WhatsApp (CallMeBot) com fallback para notificação local.

Uso pelos hooks (lê o JSON do evento na entrada padrão):
    python3 .claude/hooks/notificar.py            # Notification / StopFailure

Uso manual:
    python3 .claude/hooks/notificar.py teste "mensagem"          # envia já
    python3 .claude/hooks/notificar.py agendar 2026-12-12T15:00 "msg"
    python3 .claude/hooks/notificar.py agendamentos              # lista pendentes

Configuração pessoal (NUNCA versionar): .claude/whatsapp.local.json
    {"telefone": "+5565999999999", "apikey": "123456", "ativo": true,
     "avisar_ocioso": false, "reset_padrao_horas": 5}
Perfil (não secreto): .claude/perfil.local.json  {"nome": "...", "squad": "...", ...}

Variável NOTIFICAR_DRY_RUN=1 imprime em vez de enviar (para testes).
Somente biblioteca padrão: funciona em Linux, WSL, macOS e Windows.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
DIR_CLAUDE = RAIZ / ".claude"
ARQ_WHATS = DIR_CLAUDE / "whatsapp.local.json"
ARQ_PERFIL = DIR_CLAUDE / "perfil.local.json"
ARQ_ESTADO = DIR_CLAUDE / ".notificacao_estado.local.json"
INTERVALO_MIN_S = 120  # anti-spam por tipo de aviso
LIMITE_TEXTO = 700


def _ler_json(caminho: Path) -> dict:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _salvar_json(caminho: Path, dados: dict) -> None:
    try:
        caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _prefixo() -> str:
    p = _ler_json(ARQ_PERFIL)
    partes = ["SEPLAG-IA"]
    if p.get("squad"):
        partes.append(f"Squad {p['squad']}")
    if p.get("nome"):
        partes.append(p["nome"])
    return "[" + " · ".join(partes) + "]"


def _notificacao_local(texto: str) -> None:
    """Fallback: notificação no desktop (melhor esforço, nunca falha)."""
    try:
        if sys.platform.startswith("linux"):
            subprocess.run(["notify-send", "Claude Code", texto[:250]], timeout=5, check=False)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display notification "{texto[:200]}" with title "Claude Code"'],
                           timeout=5, check=False)
        elif os.name == "nt":
            ps = ("[reflection.assembly]::loadwithpartialname('System.Windows.Forms')|Out-Null;"
                  "$n=New-Object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::Information;"
                  f"$n.Visible=$true;$n.ShowBalloonTip(10000,'Claude Code','{texto[:200]}',1)")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=8, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def enviar(texto: str) -> bool:
    texto = f"{_prefixo()} {texto}"[:LIMITE_TEXTO]
    if os.environ.get("NOTIFICAR_DRY_RUN") == "1":
        print(f"[DRY-RUN] {texto}")
        return True
    cfg = _ler_json(ARQ_WHATS)
    ok = False
    if cfg.get("ativo", True) and cfg.get("telefone") and cfg.get("apikey"):
        url = "https://api.callmebot.com/whatsapp.php?" + urllib.parse.urlencode(
            {"phone": cfg["telefone"], "text": texto, "apikey": cfg["apikey"]})
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                ok = 200 <= r.status < 300
        except OSError:
            ok = False
    if not ok:
        _notificacao_local(texto)
    return ok


def _pode_enviar(chave: str) -> bool:
    estado = _ler_json(ARQ_ESTADO)
    agora = time.time()
    ultimo = estado.get("ultimos", {}).get(chave, 0)
    if agora - ultimo < INTERVALO_MIN_S:
        return False
    estado.setdefault("ultimos", {})[chave] = agora
    _salvar_json(ARQ_ESTADO, estado)
    return True


# ---------------------------------------------------------------- reset de limite
_PADROES_RESET = [
    # "resets 3pm", "resets at 3:30 pm", "reset at 15:00", "reinicia às 15h"
    re.compile(r"(?:resets?|reinicia|renova)\D{0,12}?(\d{1,2})(?:[:h](\d{2}))?\s*(am|pm)?", re.I),
]


def estimar_reset(texto: str, horas_padrao: float) -> tuple[datetime, bool]:
    """Retorna (quando, encontrado_no_texto). Hora local da máquina."""
    agora = datetime.now().astimezone()
    for padrao in _PADROES_RESET:
        m = padrao.search(texto or "")
        if not m:
            continue
        hora, minuto, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
        if ampm == "pm" and hora < 12:
            hora += 12
        if ampm == "am" and hora == 12:
            hora = 0
        if hora > 23 or minuto > 59:
            continue
        alvo = agora.replace(hour=hora, minute=minuto, second=0, microsecond=0)
        if alvo <= agora:
            alvo += timedelta(days=1)
        return alvo + timedelta(minutes=2), True
    return agora + timedelta(hours=horas_padrao), False


def agendar(quando: datetime, texto: str) -> None:
    """Cria um processo destacado que dorme até `quando` e envia `texto`."""
    estado = _ler_json(ARQ_ESTADO)
    pendentes = [a for a in estado.get("agendamentos", []) if a["epoch"] > time.time()]
    if any(abs(a["epoch"] - quando.timestamp()) < 1800 for a in pendentes):
        return  # já existe aviso para esse reset
    pendentes.append({"epoch": quando.timestamp(), "texto": texto, "criado": time.time()})
    estado["agendamentos"] = pendentes
    _salvar_json(ARQ_ESTADO, estado)
    args = [sys.executable, str(Path(__file__).resolve()), "_dormir_e_enviar", str(quando.timestamp()), texto]
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                    "env": {**os.environ, "CLAUDE_PROJECT_DIR": str(RAIZ)}}
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    if os.environ.get("NOTIFICAR_DRY_RUN") == "1":
        print(f"[DRY-RUN] agendado para {quando.isoformat(timespec='minutes')}: {texto}")
        return
    subprocess.Popen(args, **kwargs)  # noqa: S603 (argumentos controlados)


def _dormir_e_enviar(epoch: float, texto: str) -> None:
    while (restante := epoch - time.time()) > 0:
        time.sleep(min(restante, 300))  # acorda a cada 5 min (tolera suspensão do PC)
    enviar(texto)


# ---------------------------------------------------------------- eventos de hook
def tratar_evento(ev: dict) -> None:
    cfg = _ler_json(ARQ_WHATS)
    nome = ev.get("hook_event_name", "")
    if nome == "Notification":
        tipo = ev.get("notification_type", "")
        msg = (ev.get("message") or "").strip()
        if tipo in ("permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"):
            if _pode_enviar(tipo):
                enviar(f"🔐 O Claude precisa de você: {msg or 'aprovação pendente'}. Abra o terminal para responder.")
        elif tipo == "idle_prompt":
            if cfg.get("avisar_ocioso", False) and _pode_enviar(tipo):
                enviar("✅ O Claude terminou a tarefa e está aguardando sua próxima instrução.")
        elif tipo.startswith("quota_auto_resume"):
            if _pode_enviar(tipo):
                enviar(f"⏳ Aviso de cota: {msg or tipo}.")
        elif tipo in ("auth_storage_failure",):
            if _pode_enviar(tipo):
                enviar(f"⚠️ Problema de autenticação do Claude Code: {msg}")
        return

    if nome == "StopFailure":
        erro = ev.get("error", "unknown")
        detalhe = " ".join(str(x) for x in (ev.get("last_assistant_message"), ev.get("error_details")) if x)
        if erro in ("rate_limit", "billing_error", "account_on_hold"):
            quando, achou = estimar_reset(detalhe, float(cfg.get("reset_padrao_horas", 5)))
            hora = quando.strftime("%d/%m %H:%M")
            origem = "informado pelo Claude" if achou else "estimado"
            if _pode_enviar("limite"):
                enviar(f"⛔ Limite de uso atingido ({erro}). Retorno {origem}: {hora}. "
                       f"O handoff deve estar na issue. Detalhe: {detalhe[:200]}")
            agendar(quando, "🔄 Seus tokens do Claude devem ter voltado agora. Abra o Claude Code no projeto "
                            "e rode /retomar para continuar de onde parou.")
        elif erro in ("authentication_failed", "oauth_org_not_allowed"):
            if _pode_enviar(erro):
                enviar(f"⚠️ O Claude parou por autenticação ({erro}). Faça login de novo no Claude Code.")
        else:
            if _pode_enviar(f"falha_{erro}"):
                enviar(f"⚠️ O Claude parou por erro de API ({erro}). {detalhe[:200]}")


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "teste":
        return 0 if enviar(" ".join(argv[2:]) or "Teste de notificação do Claude Code ✅") else 1
    if len(argv) >= 4 and argv[1] == "agendar":
        quando = datetime.fromisoformat(argv[2])
        if quando.tzinfo is None:
            quando = quando.astimezone()
        agendar(quando, " ".join(argv[3:]))
        return 0
    if len(argv) >= 2 and argv[1] == "agendamentos":
        for a in _ler_json(ARQ_ESTADO).get("agendamentos", []):
            if a["epoch"] > time.time():
                print(datetime.fromtimestamp(a["epoch"]).isoformat(timespec="minutes"), a["texto"])
        return 0
    if len(argv) >= 4 and argv[1] == "_dormir_e_enviar":
        _dormir_e_enviar(float(argv[2]), " ".join(argv[3:]))
        return 0
    try:
        bruto = sys.stdin.read()
        ev = json.loads(bruto) if bruto.strip() else {}
    except ValueError:
        return 0
    try:
        tratar_evento(ev)
    except Exception:  # noqa: BLE001 — hook nunca pode quebrar a sessão
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
