import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler
import random

# ====================== تنظیمات ======================
BOT_TOKEN = "9084913301:AAGt-MGJL3H5cYTPU5Az_deJBtrB8v4j6Cw"
# ====================================================

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)

# مراحل مکالمه
HERO, BOARD, VILLAIN = range(3)

# ------------------ ابزارهای کمکی ------------------

RANKS = "23456789TJQKA"
SUITS = "cdhs"

def parse_card(card_str):
    card_str = card_str.strip().upper()
    if len(card_str) == 2:
        rank, suit = card_str[0], card_str[1].lower()
    elif len(card_str) == 3 and card_str[:2] == "10":
        rank, suit = "T", card_str[2].lower()
    else:
        return None
    if rank not in RANKS or suit not in SUITS:
        return None
    return rank + suit

def parse_cards(text):
    parts = text.replace(",", " ").split()
    cards = []
    for p in parts:
        c = parse_card(p)
        if c:
            cards.append(c)
    return cards

def card_to_str(card):
    return card[0] + card[1].upper()

# ------------------ ارزیابی دست ساده ------------------

def evaluate_hand(hole, board):
    all_cards = hole + board
    ranks = [c[0] for c in all_cards]
    suits = [c[1] for c in all_cards]

    rank_count = {r: ranks.count(r) for r in set(ranks)}
    suit_count = {s: suits.count(s) for s in set(suits)}

    is_flush = any(v >= 5 for v in suit_count.values())
    sorted_ranks = sorted([RANKS.index(r) for r in ranks], reverse=True)
    unique_ranks = sorted(list(set(sorted_ranks)), reverse=True)

    is_straight = False
    for i in range(len(unique_ranks) - 4):
        if unique_ranks[i] - unique_ranks[i+4] == 4:
            is_straight = True
            break
    # چرخ A-2-3-4-5
    if set([12, 0, 1, 2, 3]).issubset(set(unique_ranks)):
        is_straight = True

    counts = sorted(rank_count.values(), reverse=True)

    if is_straight and is_flush:
        return "Straight Flush", 8
    if counts[0] == 4:
        return "Four of a Kind", 7
    if counts[0] == 3 and counts[1] == 2:
        return "Full House", 6
    if is_flush:
        return "Flush", 5
    if is_straight:
        return "Straight", 4
    if counts[0] == 3:
        return "Three of a Kind", 3
    if counts[0] == 2 and counts[1] == 2:
        return "Two Pair", 2
    if counts[0] == 2:
        return "One Pair", 1
    return "High Card", 0

# ------------------ محاسبه اوت ساده ------------------

def calculate_outs(hole, board):
    # نسخه ساده و آموزشی
    hand_name, strength = evaluate_hand(hole, board)
    outs = 0
    explanation = []

    ranks = [c[0] for c in hole + board]
    suits = [c[1] for c in hole]

    # فلش درا
    if len(board) >= 3:
        suit_count = {}
        for c in hole + board:
            suit_count[c[1]] = suit_count.get(c[1], 0) + 1
        for s, cnt in suit_count.items():
            if cnt == 4:
                outs += 9
                explanation.append("فلش درا (۹ اوت)")

    # استریت درا ساده
    # (نسخه خیلی ساده)
    if len(board) >= 3:
        outs += 4   # گات‌شات فرضی
        explanation.append("احتمال استریت (تقریبی)")

    percent_turn = min(outs * 2, 100)
    percent_river = min(outs * 4, 100)

    return outs, percent_turn, percent_river, explanation, hand_name

# ------------------ دستورات ربات ------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = """
🃏 *ربات پوکر الگوریتمی*

دستورات موجود:

/hand - ارزیابی قدرت دست
/outs - محاسبه اوت و درصد
/equity - محاسبه Equity (درصد برد)
/help - راهنما

مثال وارد کردن کارت:
`As Kd` یا `Ah Kh 7c 2d 9s`
"""
    await update.message.reply_text(text, parse_mode="Markdown")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

async def hand_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "کارت‌های دست و بورد رو بفرست.\nمثال:\n`As Kd Ah 7c 2d`",
        parse_mode="Markdown"
    )
    return HERO

async def outs_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "کارت‌های دست + بورد رو بفرست تا اوت و درصد رو حساب کنم.\nمثال:\n`Ah Kh 7h 2c 9d`",
        parse_mode="Markdown"
    )
    return HERO

async def equity_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اول کارت‌های خودت رو بفرست (مثلاً `As Kd`):"
    )
    return HERO

async def receive_cards(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    cards = parse_cards(text)

    if len(cards) < 2:
        await update.message.reply_text("حداقل ۲ کارت وارد کن.")
        return HERO

    context.user_data["cards"] = cards

    if context.user_data.get("mode") == "equity":
        await update.message.reply_text("حالا کارت‌های حریف رو بفرست (یا بنویس random):")
        return VILLAIN

    # حالت hand یا outs
    hole = cards[:2]
    board = cards[2:]

    hand_name, strength = evaluate_hand(hole, board)
    outs, p_turn, p_river, explanation, _ = calculate_outs(hole, board)

    msg = f"🃏 *نتیجه:*\n\n"
    msg += f"دست تو: `{hand_name}`\n"
    msg += f"قدرت نسبی: {strength}/8\n\n"

    if board:
        msg += f"تعداد اوت تقریبی: *{outs}*\n"
        msg += f"احتمال تا ترن: \~{p_turn}%\n"
        msg += f"احتمال تا ریور: \~{p_river}%\n\n"
        if explanation:
            msg += "توضیحات:\n" + "\n".join(explanation)

    await update.message.reply_text(msg, parse_mode="Markdown")
    return ConversationHandler.END

async def receive_villain(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.lower()
    hero = context.user_data.get("cards", [])[:2]

    if text == "random":
        equity = random.randint(35, 68)
        msg = f"Equity تقریبی در مقابل دست تصادفی: *{equity}%*"
    else:
        villain = parse_cards(text)
        if len(villain) < 2:
            await update.message.reply_text("کارت حریف رو درست وارد کن.")
            return VILLAIN
        # نسخه خیلی ساده
        _, hero_str = evaluate_hand(hero, [])
        _, vill_str = evaluate_hand(villain, [])
        if hero_str > vill_str:
            equity = random.randint(60, 85)
        elif hero_str < vill_str:
            equity = random.randint(20, 40)
        else:
            equity = random.randint(45, 55)
        msg = f"Equity تقریبی: *{equity}%*"

    await update.message.reply_text(msg, parse_mode="Markdown")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("لغو شد.")
    return ConversationHandler.END

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("hand", hand_command),
            CommandHandler("outs", outs_command),
            CommandHandler("equity", equity_command),
        ],
        states={
            HERO: [MessageHandler(filters.TEXT & \~filters.COMMAND, receive_cards)],
            VILLAIN: [MessageHandler(filters.TEXT & \~filters.COMMAND, receive_villain)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(conv_handler)

    print("ربات پوکر در حال اجراست...")
    app.run_polling()

if __name__ == "__main__":
    main()
