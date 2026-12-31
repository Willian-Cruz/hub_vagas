"""Aviso de problemas na coleta, por webhook do Discord ou e-mail.

Variáveis opcionais: NOTIFICACAO_WEBHOOK_URL ou SMTP_HOST, SMTP_PORT, SMTP_USER,
SMTP_PASS, NOTIFICACAO_EMAIL_FROM e NOTIFICACAO_EMAIL_TO. Sem canal configurado,
o aviso fica só no log. Uma falha de envio nunca interrompe a coleta.
"""
import os
import smtplib
from email.message import EmailMessage

import requests

from app.utils.logger import get_logger

logger = get_logger(__name__)
LIMITE_DO_DISCORD = 2000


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
