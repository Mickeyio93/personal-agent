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

## Online zetten (eigen server, bijv. DigitalOcean)

Zo draait de agent dag en nacht, ook als je Mac uit staat. Je hebt een Ubuntu-server nodig
(een DigitalOcean Droplet met 1 GB geheugen is genoeg). Alles gaat via de **Droplet Console**:
klik in DigitalOcean op je Droplet → **Access** → **Launch Droplet Console**.

**1. Toegangssleutel voor GitHub maken.** Plak in de console:

```bash
ssh-keygen -t ed25519 -N "" -f /root/.ssh/personal_agent -C personal-agent-server && cat /root/.ssh/personal_agent.pub
```

Kopieer de regel die begint met `ssh-ed25519`. Ga op GitHub naar je repo `personal-agent` →
**Settings → Deploy keys → Add deploy key**. Titel: `server`, plak de regel bij Key, laat
"Allow write access" **uit** en klik **Add key**. De server kan de code nu alleen lezen.

**2. Code ophalen en installeren.** Plak in de console:

```bash
git clone -c core.sshCommand="ssh -i /root/.ssh/personal_agent -o StrictHostKeyChecking=accept-new" git@github.com:Mickeyio93/personal-agent.git /opt/personal-agent && bash /opt/personal-agent/deploy/install-server.sh
```

Het script installeert alles en vraagt onderweg twee dingen:
- een **Tailscale-link**: open die op je Mac en log in met hetzelfde account als op je iPhone;
- je **instellingen**: er opent een editor, plak daar de inhoud van de `.env` van je Mac
  (op je Mac: `open -e ~/personal-agent/.env`, alles kopiëren). Opslaan met Control+O, Enter,
  sluiten met Control+X.

Aan het eind toont het script de nieuwe URL voor Health Auto Export en het adres van je
dashboard (beide via Tailscale, dus alleen bereikbaar vanaf je eigen apparaten).

**3. Afronden.**
- Stop de agent op je Mac (Control+C). Er mag er maar één tegelijk draaien.
- Pas in Health Auto Export bij **beide** automatiseringen de URL aan naar de nieuwe.

**Daarna:** na elke merge op GitHub werkt de server zichzelf binnen 10 minuten bij.
Logboek bekijken in de console: `journalctl -u personal-agent -f` (stoppen met Control+C).
Het geheugen van je Mac gaat niet mee: exporteer je gezondheidsdata één keer opnieuw.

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
- Op de server luistert de agent alleen op het Tailscale-adres, dus niet op internet. Hij draait
  als aparte gebruiker `agent` die alleen in `/var/lib/personal-agent` mag schrijven. De
  GitHub-sleutel van de server kan alleen lezen. Na een foute sleutel of een fout wachtwoord
  wacht de server een seconde, zodat raden zinloos is.

## Tests

```bash
pytest
```

## Roadmap

1. **Basis** (deze versie): bot, orchestrator, coaches, geheugen, weekreview.
2. **Data**: Apple Watch + MyFitnessPal via Health Auto Export (klaar), Strava API,
   Moneybird alleen-lezen.
3. **Dashboard** (klaar): doelen, kerncijfers en trends op je Mac en iPhone.
4. **Online** (klaar, zie hierboven): eigen server via Tailscale met automatische updates. Later: back-ups.
