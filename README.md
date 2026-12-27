# Persoonlijke agent

Eén persoonlijke hoofdagent in Telegram met een team van coaches: personal trainer, voedingscoach,
mental coach, business coach en target coach 2027. Alle coaches delen één geheugen en letten samen
op balans. Elke zondag om 19:00 krijg je een weekreview.

Dit is **fase 1**: de bot, de orchestrator, de vijf coaches, het gedeelde geheugen en de weekreview.
Koppelingen met Strava, Apple Health/MyFitnessPal en Moneybird volgen in fase 2.

## Hoe het werkt

```
Telegram ──► bot (alleen jouw user-ID) ──► orchestrator (Claude)
                                              │  tools
                     ┌────────────────────────┼─────────────────────────┐
                consult_coach            geheugen-tools            weekreview (zo 19:00)
          trainer · voeding · mentaal   profiel · doelen ·        alle coaches ► één bericht
          business · doelen             metrics · notities
                     └──────────────► gedeeld geheugen (SQLite, lokaal) ◄──┘
```

- `src/personal_agent/agent.py` – orchestrator: kiest coaches, voegt advies samen, slaat feiten op.
- `src/personal_agent/coaches.py` – rollen en instructies van de vijf coaches.
- `src/personal_agent/memory.py` – gedeeld geheugen: profiel, doelen 2027, metrics, notities, chat.
- `src/personal_agent/review.py` – wekelijkse review.
- `src/personal_agent/bot.py` – Telegram-bot met allowlist en commando's.

## Installatie op je Mac

1. **Python 3.11 of nieuwer.** Check met `python3 --version`. Te oud? `brew install python@3.12`.
2. **Code ophalen en installeren**
   ```bash
   git clone https://github.com/Mickeyio93/personal-agent.git
   cd personal-agent
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```
3. **Telegram-bot aanmaken**: open Telegram, zoek **@BotFather**, stuur `/newbot`, kies een naam
   en gebruikersnaam. Je krijgt een token.
4. **Configuratie**
   ```bash
   cp .env.example .env
   chmod 600 .env
   ```
   Zet het token bij `TELEGRAM_BOT_TOKEN`.
5. **Claude-toegang**: de Claude API wordt apart van je Claude-abonnement afgerekend, via een
   [Claude Console](https://platform.claude.com)-account.
   Makkelijkst: installeer de `ant` CLI en log in met `ant auth login` (geen sleutel nodig).
   Of maak in de Console een API-sleutel en zet die bij `ANTHROPIC_API_KEY` in `.env`.
6. **Je Telegram-ID vinden**: zet tijdelijk `TELEGRAM_ALLOWED_USER_IDS=0`, start de bot
   (`personal-agent`), stuur `/id` naar je bot, vul het getal in bij `TELEGRAM_ALLOWED_USER_IDS`
   en start opnieuw.
7. **Starten**: `personal-agent` (stoppen met Ctrl+C). De bot draait zolang je Mac aan staat.

Commando's in Telegram: `/start`, `/doelen`, `/review`, `/vergeet`, `/id`.

## Beveiliging (fase 1)

- De bot reageert alleen op de ID's in `TELEGRAM_ALLOWED_USER_IDS`; andere berichten worden
  genegeerd en gelogd.
- Tokens staan in `.env` (rechten 600, in `.gitignore`), nooit in de code.
- Het geheugen is een lokaal SQLite-bestand in `data/` met rechten 600. Zet **FileVault** aan
  (Systeeminstellingen → Privacy en beveiliging) zodat je schijf versleuteld is.
- Naar Claude gaat alleen de context van een gesprek (een samenvatting van het geheugen plus je
  vraag). Via de API wordt die standaard niet gebruikt om modellen te trainen.
- De agent kan niets betalen, versturen of verwijderen buiten zijn eigen geheugen.

## Tests

```bash
pytest
```

## Roadmap

1. **Basis** (deze versie): bot, orchestrator, coaches, geheugen, weekreview.
2. **Data**: Strava API, Apple Watch + MyFitnessPal via Apple Health en Health Auto Export,
   Moneybird alleen-lezen.
3. **Dashboard**: lokaal web-dashboard met doelen en trends.
4. **Online**: EU-server of thuisserver, dashboard via Tailscale of tunnel met login, back-ups.
