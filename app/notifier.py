"""Avisos sobre a coleta.

`sinalizar` informa o resultado de cada coleta ao Healthchecks.io, em
HEALTHCHECK_URL. É ele que avisa por e-mail quando chega um sinal de falha ou
quando nenhum sinal chega no prazo, inclusive com este computador desligado.

`notificar` manda a mensagem direto, por webhook do Discord ou e-mail.

Variáveis opcionais: NOTIFICACAO_WEBHOOK_URL ou SMTP_HOST, SMTP_PORT, SMTP_USER,
SMTP_PASS, NOTIFICACAO_EMAIL_FROM e NOTIFICACAO_EMAIL_TO. Sem canal configurado,
o aviso fica só no log. Uma falha de envio nunca interrompe a coleta.
"""
import os
import smtplib
import time
from email.message import EmailMessage

import requests

from app.utils.logger import get_logger

logger = get_logger(__name__)
LIMITE_DO_DISCORD = 2000
# Esperas entre as tentativas do sinal, em segundos: somam cerca de 4 minutos. O sleep não conta o
# tempo suspenso, então a rede tem esse prazo para voltar depois que o computador acorda.
ESPERAS_DO_SINAL = (2, 4, 8, 16, 32, 60, 60, 60)


def sinalizar(sucesso: bool, resumo: str) -> bool:
    """Envia o resultado ao Healthchecks.io. Devolve True se ele recebeu.

    Sem rede, insiste por alguns minutos: o computador pode ter acabado de acordar.
    """
    endereco = os.getenv("HEALTHCHECK_URL", "").strip().rstrip("/")
    if not endereco:
        return False
    if not sucesso:
        endereco += "/fail"
    esperas = iter(ESPERAS_DO_SINAL)
    while True:
        try:
            requests.post(endereco, data=resumo.encode(), timeout=10).raise_for_status()
        except requests.RequestException as exc:
            # Só o tipo: a mensagem traz o endereço, que é secreto.
            logger.warning("Sinal não enviado ao Healthchecks.io: %s", type(exc).__name__)
            espera = next(esperas, None)
            if espera is None or _endereco_recusado(exc):
                return False
            time.sleep(espera)
        else:
            return True


def _endereco_recusado(exc: requests.RequestException) -> bool:
    """Resposta 4xx, fora a 429, indica endereço errado: insistir não adianta."""
    resposta = exc.response
    return resposta is not None and 400 <= resposta.status_code < 500 and resposta.status_code != 429


def notificar(assunto: str, corpo: str) -> bool:
    """Envia pelo primeiro canal que funcionar. Devolve True se algum funcionou."""
    canais = {"NOTIFICACAO_WEBHOOK_URL": _enviar_webhook, "SMTP_HOST": _enviar_email}
    for variavel, enviar in canais.items():
        if not os.getenv(variavel):
            continue
        try:
            enviar(assunto, corpo)
        except (requests.RequestException, smtplib.SMTPException, OSError, ValueError) as exc:
            # Só o tipo: a mensagem do requests traz a URL do webhook, que é secreta.
            logger.error("Falha ao enviar aviso (%s): %s", variavel, type(exc).__name__)  # noqa: TRY400
        else:
            return True
    if not os.getenv("HEALTHCHECK_URL"):
        logger.warning("Aviso não enviado: %s\n%s", assunto, corpo)
    return False


def _enviar_webhook(assunto: str, corpo: str) -> None:
    mensagem = f"{assunto}\n{corpo}"[:LIMITE_DO_DISCORD]
    resposta = requests.post(
        os.environ["NOTIFICACAO_WEBHOOK_URL"], json={"content": mensagem}, timeout=10
    )
    resposta.raise_for_status()


def _enviar_email(assunto: str, corpo: str) -> None:
    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = os.getenv("NOTIFICACAO_EMAIL_FROM", "hub-vagas@localhost")
    mensagem["To"] = os.getenv("NOTIFICACAO_EMAIL_TO", "root@localhost")
    mensagem.set_content(corpo)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "25")), timeout=10) as smtp:
        if os.getenv("SMTP_USER") and os.getenv("SMTP_PASS"):
            smtp.starttls()
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        smtp.send_message(mensagem)
