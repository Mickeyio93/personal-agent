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

## Apple Watch en MyFitnessPal koppelen (Health Auto Export)

Je iPhone stuurt je gezondheidsdata via de app **Health Auto Export** naar de agent op je Mac.
De agent bewaart alleen: stappen, actieve energie, hardloopafstand, VO2 max, rusthartslag, HRV,
slaap, kcal en macro's (eiwit, koolhydraten, vet), gewicht en een samenvatting per workout.
GPS-routes en alle andere gezondheidsdata worden genegeerd.

**1. Geheime sleutel maken.** Typ in de Terminal (in de map `personal-agent`, venv actief):
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```
Zet de uitkomst in `.env` achter `HEALTH_WEBHOOK_SECRET=` en herstart de bot. In de Terminal
verschijnt `Webserver (health/dashboard) luistert op 0.0.0.0:8787`. Vraagt macOS of Python inkomende
verbindingen mag accepteren, kies dan **Sta toe**.

**2. Zorg dat je iPhone je Mac kan bereiken.** Aanrader: **Tailscale** (gratis, versleuteld,
werkt overal). Installeer Tailscale op je Mac (tailscale.com/download) en op je iPhone (App Store),
log op beide in met hetzelfde account. In de Tailscale-app op je Mac zie je de naam van je Mac,
bijvoorbeeld `mbp-van-mike`. Je adres wordt dan `http://mbp-van-mike:8787/health`.
Test op je iPhone in Safari: `http://mbp-van-mike:8787/ping` moet `ok` tonen.

(Alleen thuis werkt ook: gebruik dan het IP-adres van je Mac uit Systeeminstellingen → Wi-Fi →
Details, bijvoorbeeld `http://192.168.1.23:8787/health`.)

**3. Automatisering in Health Auto Export.** Maak een nieuwe automatisering van het type
**REST API** en stel in:
- URL: het adres uit stap 2 (eindigend op `/health`)
- Headers: sleutel `X-API-Key`, waarde: je geheime sleutel uit stap 1
- Format: JSON
- Data: Health Metrics (kies de metrics hierboven) en Workouts
- Summarize Data: aan, met interval per dag
- Route Data: uit
- Frequentie: bijvoorbeeld elk uur

Druk op handmatig synchroniseren om te testen. In de Terminal zie je dan
`Apple Health-data ontvangen: {...}`. Vraag daarna aan je bot: "Hoe sliep ik afgelopen nacht?"

Goed om te weten: iOS geeft gezondheidsdata alleen vrij als je iPhone ontgrendeld is, en de
Mac moet aan staan. Gemiste synchronisaties komen bij de volgende keer alsnog binnen.

## Dashboard

Een overzicht van je doelen, kerncijfers (laatste 7 dagen vs. de week ervoor) en trends:
hardloop-km per week, slaap, rusthartslag, HRV en macro's.

1. Kies een wachtwoord van minstens 12 tekens en zet het in `.env`:
   `DASHBOARD_PASSWORD=...`
2. Herstart de bot.
3. Open op je Mac `http://localhost:8787/`. Op je iPhone gebruik je het Tailscale-adres,
   bijvoorbeeld `http://100.105.234.107:8787/`. Gebruikersnaam maakt niet uit, het wachtwoord
   is dat uit `.env`. Tip: zet de pagina op je beginscherm via Deel → Zet op beginscherm.

## Online zetten (Railway)

Zo draait de agent dag en nacht, ook als je Mac uit staat. Kosten: het Hobby-abonnement van
Railway (ongeveer $5 per maand) plus je Claude API-gebruik.

1. Ga naar railway.com en log in met je GitHub-account. Kies het **Hobby**-abonnement.
2. Klik **New Project → Deploy from GitHub repo** en kies `personal-agent`. Geeft Railway aan
   dat het geen toegang heeft, klik dan op de knop om Railway toegang tot die ene repo te geven.
3. Klik op het blok `personal-agent` → tabblad **Variables** → **Raw Editor**. Open op je Mac je
   `.env` (`open -e ~/personal-agent/.env`), kopieer alles en plak het in de Raw Editor. Zet er
   deze regel onder en klik **Update Variables**:
   `RAILWAY_RUN_UID=0`
4. Klik met rechts op het blok `personal-agent` → **Attach volume** (of via het `+`-menu
   **Volume**). Vul als mount path in: `/app/data`. Hier staat je geheugen veilig opgeslagen.
5. Tabblad **Settings → Networking → Generate Domain**. Vraagt Railway om een poort, vul dan
   `8787` in. Je krijgt een adres zoals `https://personal-agent-production.up.railway.app`.
6. **Stop de agent op je Mac** (Control+C in Terminal). Er mag er maar één tegelijk draaien,
   anders krijgen ze ruzie over je Telegram-berichten.
7. Pas in Health Auto Export bij **beide** automatiseringen de URL aan naar
   `https://JOUW-ADRES.up.railway.app/health` (de sleutel blijft gelijk).
8. Je dashboard staat nu op `https://JOUW-ADRES.up.railway.app/`, overal bereikbaar, met
   hetzelfde wachtwoord. Tailscale heb je hiervoor niet meer nodig.

Na elke merge op GitHub zet Railway de nieuwe versie automatisch live. Het geheugen van je Mac
gaat niet mee: exporteer je gezondheidsdata één keer opnieuw, je doelen staan er vanzelf in.

## Beveiliging

- De bot reageert alleen op de ID's in `TELEGRAM_ALLOWED_USER_IDS`; andere berichten worden
  genegeerd en gelogd.
- Tokens staan in `.env` (rechten 600, in `.gitignore`), nooit in de code.
- Het geheugen is een lokaal SQLite-bestand in `data/` met rechten 600. Zet **FileVault** aan
  (Systeeminstellingen → Privacy en beveiliging) zodat je schijf versleuteld is.
- Naar Claude gaat alleen de context van een gesprek (een samenvatting van het geheugen plus je
  vraag). Via de API wordt die standaard niet gebruikt om modellen te trainen.
- De agent kan niets betalen, versturen of verwijderen buiten zijn eigen geheugen.
- Het dashboard staat alleen aan als `DASHBOARD_PASSWORD` is ingesteld, vraagt bij elk bezoek
  om dat wachtwoord en laadt geen scripts van buitenaf.
- Het health-ontvangstpunt staat alleen aan als `HEALTH_WEBHOOK_SECRET` is ingesteld, accepteert
  alleen verzoeken met die sleutel en slaat alleen de genoemde metrics op. Via Tailscale is het
  verkeer tussen iPhone en Mac versleuteld; zet poort 8787 nooit open in je router.
- Online (Railway) loopt alles via https. Na een foute sleutel of een fout wachtwoord wacht de
  server een seconde, zodat raden zinloos is. Gebruik daarom online een lang wachtwoord
  (20+ tekens) en een lange sleutel. Kies bij je service onder **Settings → Regions**
  voor **EU West**, dan staat je data in Europa.

## Tests

```bash
pytest
```

## Roadmap

1. **Basis** (deze versie): bot, orchestrator, coaches, geheugen, weekreview.
2. **Data**: Apple Watch + MyFitnessPal via Health Auto Export (klaar), Strava API,
   Moneybird alleen-lezen.
3. **Dashboard** (klaar): doelen, kerncijfers en trends op je Mac en iPhone.
4. **Online** (klaar, zie hierboven): Railway met volume en https. Later: automatische back-ups.
