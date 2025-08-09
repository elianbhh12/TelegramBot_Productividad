import asyncio
import os
from datetime import time, datetime, timedelta
from zoneinfo import ZoneInfo
import logging
logging.basicConfig(level=logging.INFO)
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes,
)

TZ = ZoneInfo("America/Bogota")
BOT_TOKEN = "8494876048:AAFwKWloOjylwcZesbQk_776hF3QEXHKfGc"

# --- Definición de la agenda (en punto de inicio de cada bloque) ---
# Formato: (HH, MM, "mensaje")
DAILY_SCHEDULE = [
    (8, 30,  "⏰ Lectura ligera (20–30 min) — Café en mano, libro abierto y mente lista para arrancar."),
    (9, 0,   "📚 Bloque de estudio — Python, Power Platform o inglés. Enfoque total, cero distracciones."),
    (11, 15, "🧠 Proyecto personal — Avanza en SmartBytes, blog o contenido. Crea algo que te acerque a tu meta."),
    (13, 0,  "🍽️ Almuerzo — Disfruta la comida y la conversación."),
    (14, 30, "🏋️‍♂️ Gimnasio  — Calienta, entrena con técnica y mide tu progreso."),
    (16, 30,  "🎮 Entretenimiento controlado — Relájate con juegos hasta las 6:00, sin perder el foco."),
    (18, 0,  "👩‍👦 Tiempo de Familia — Charla, actividad o simplemente compartir el momento."),
    (19, 30, "🍲 Cena en familia — Energía para cerrar el día."),
    (20, 30, "🎮 Ocio ligero — Lectura o juego relajado. Manténlo tranquilo."),
    (22, 30, "🌙 Desconexión total — Prepara todo para dormir, apaga pantallas y baja el ritmo."),

]

# Estado simple en memoria
STATE = {
    "paused": False,
    "chat_id": None,
    "next_job_name": None,  # para /snooze
}

def schedule_jobs(app: Application, chat_id: int):
    """Programa los jobs diarios para el chat_id dado."""
    # Limpia jobs previos para reprogramar limpio
    for j in app.job_queue.jobs():
        j.schedule_removal()

    now = datetime.now(TZ)
    for idx, (hh, mm, msg) in enumerate(DAILY_SCHEDULE):
        t = time(hour=hh, minute=mm, tzinfo=TZ)
        job = app.job_queue.run_daily(
            callback=send_alert,
            time=t,
            data={"chat_id": chat_id, "text": msg, "name": f"job_{idx}"},
            name=f"job_{idx}",
        )
    # Job “marcador” para guardar el próximo; se actualiza en cada envío
    # (La propia send_alert actualizará STATE["next_job_name"])

async def send_alert(context: ContextTypes.DEFAULT_TYPE):
    """Envía la alerta si no está en pausa. Guarda el nombre del job actual."""
    job = context.job
    data = job.data or {}
    chat_id = data.get("chat_id")
    text = data.get("text")
    job_name = data.get("name")

    # Actualiza el “siguiente” (en realidad: el último disparado)
    STATE["next_job_name"] = job_name

    if STATE["paused"]:
        return

    if chat_id:
        await context.bot.send_message(chat_id=chat_id, text=text)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    STATE["chat_id"] = chat_id
    STATE["paused"] = False
    schedule_jobs(context.application, chat_id)
    await update.message.reply_text(
        "✅ Bot configurado. Te avisaré en cada bloque.\n"
        "Comandos: /agenda /pausa /reanudar /snooze <min>"
    )

async def agenda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    lines = []
    for hh, mm, msg in DAILY_SCHEDULE:
        lines.append(f"{hh:02d}:{mm:02d} — {msg}")
    await context.bot.send_message(chat_id=chat_id,
                                   text="📅 Agenda de hoy (hora local):\n" + "\n".join(lines))

async def pausa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    STATE["paused"] = True
    await update.message.reply_text("⏸️ Alertas en pausa. Usa /reanudar para activarlas de nuevo.")

async def reanudar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    STATE["paused"] = False
    await update.message.reply_text("▶️ Alertas reanudadas. Volvemos al flow.")

async def snooze(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Pospone la siguiente alerta X minutos (por defecto 10)."""
    try:
        minutes = int(context.args[0]) if context.args else 10
        minutes = max(1, min(minutes, 120))
    except ValueError:
        minutes = 10

    chat_id = STATE.get("chat_id")
    if not chat_id:
        await update.message.reply_text("Primero ejecuta /start para registrar el chat.")
        return

    # Crea un job único de “snooze” y cancela el siguiente inmediato si fuera necesario.
    run_at = datetime.now(TZ) + timedelta(minutes=minutes)
    context.application.job_queue.run_once(
        callback=lambda c: c.bot.send_message(chat_id=chat_id, text=f"⏰ Recordatorio (snooze): vuelve al bloque en curso."),
        when=run_at,
        name=f"snooze_{int(run_at.timestamp())}",
    )
    await update.message.reply_text(f"😴 Snooze activado: te recuerdo en {minutes} min.")

    

def main():
    if not BOT_TOKEN:
        raise RuntimeError("Falta BOT_TOKEN en variables de entorno.")

    app = Application.builder().token(BOT_TOKEN).build()
    _ = app.job_queue  # fuerza la inicialización

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("agenda", agenda))
    app.add_handler(CommandHandler("pausa", pausa))
    app.add_handler(CommandHandler("reanudar", reanudar))
    app.add_handler(CommandHandler("snooze", snooze))

    # Importante: PTB usa asyncio; esto bloquea hasta CTRL+C
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
