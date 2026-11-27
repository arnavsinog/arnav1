# Kabir Reply Bot (Hormozi style)

Drafts YouTube comment replies in Kabir's voice with Alex Hormozi's cadence: short, blunt, value-first.

## Setup
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
# For real YouTube use: put OAuth desktop credentials in client_secret.json
```

## Use
```bash
python bot.py --demo                    # try it on sample_comments.json
python bot.py --channel-id UCxxxxxxxx   # draft replies for unanswered comments
# review drafts.json, set "approved": true on the ones you want
python bot.py --post                    # posts approved drafts only
```

## Safety
- Draft-first: nothing posts without `approved: true` (or `--auto-approve`).
- Trolls, spam, business inquiries, and sensitive topics (money/health/legal) are always skipped for a human.
- Replies over 280 chars or containing links are dropped.
- `state.json` prevents double-replying.

Edit `hormozi_style.md` to tune the voice. Set `REPLY_MODEL` to change the model.
