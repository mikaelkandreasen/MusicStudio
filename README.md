# Familiens musikstudie

Selvhostet musikstudie i browseren til familien: syng til en karaokesang, vælg en stemmeeffekt (Auto-Tune m.m.) bagefter, gem og hent resultatet. Kører på egen server i Docker. Ingen reklamer, ingen sociale funktioner, ingen skyafhængighed (kun Cloudflare til certifikat).

Version: se `VERSION`. Kode: MIT (`LICENSE`). Designfilerne: `LICENSE-DESIGN.md`.

## Hvad er hvad
| Del | Opgave |
|---|---|
| `app` | FastAPI-server og brugerflade (dansk, SAEM-design). Pitch-rettelse med WORLD-vocoder, effekter og eksport med ffmpeg. |
| `caddy` | HTTPS på port 443 (færdigbygget image `caddybuilds/caddy-cloudflare`). Certifikat via Cloudflare DNS-01, så serveren ikke skal være åben mod internettet. `caddy/Dockerfile` er en reserve, hvis du selv vil bygge Caddy. |
| `backup` | Nattelig tar.gz i `data/backups` (7 stk.), valgfrit videre til Jottacloud via rclone. |

Data ligger på værten i `DATA_DIR` (standard `/srv/music-studio`): `state`, `samples`, `projects`, `recordings`, `exports`, `backups`, `import`.

## Opsætning (første gang)
1. **DNS lokalt:** I AdGuard Home (nuc14), Filters, DNS rewrites: `studio.saem.dk` peger på `192.168.1.235`. Ingen offentlig DNS-post er nødvendig.
2. **Cloudflare-token:** Cloudflare, My Profile, API Tokens, Create Token, skabelonen "Edit zone DNS", Zone Resources: kun `saem.dk`. Kopiér tokenet direkte ind i Dockhand (se 4). Del det aldrig i en chat.
3. **GitHub:** Pak zip-filen ud oven i din lokale repo-mappe (så `.git` følger med), åbn GitHub Desktop, tryk Commit to main, og Push origin. Repoet bør være privat.
4. **Dockhand:** Opret en stack fra Git med dette repo og `docker-compose.yml`. Miljøvariabler:
   - `CLOUDFLARE_API_TOKEN` (hemmelig)
   - `ADMIN_PASSWORD` (mindst 8 tegn, ikke "change-me")
   - valgfrit: `ADMIN_USER`, `DOMAIN`, `DATA_DIR`, `STUDIO_SUBNET`, `BACKUP_REMOTE`
   Deploy. Første bygning tager nogle minutter (pyworld og Caddy bygges).
5. Åbn `https://studio.saem.dk` på Windows-pc'en. Certifikatet hentes ved første opstart og kan tage et minut. Se `docker logs` for caddy, hvis det ikke lykkes.
6. Gå til Admin, log ind, og opret profiler. Læg sange ind under Sange, enten ved at vælge filerne eller ved at kopiere dem til `DATA_DIR/import` og trykke "Hent fra importmappen". Originalerne røres ikke.
7. Under Admin, Mikrofon: vælg den rigtige mikrofon.

Fra andre steder: brug Tailscale til hjemmenetværket. Lyd går aldrig gennem Cloudflare.

## Automatik på GitHub
Ved hver push til `main` kører Actions: tests, derefter bygges to Docker-pakker til GitHub Packages (`ghcr.io/mikaelkandreasen/music-studio-app` og `-backup`) med versionen fra `VERSION` og `latest`. Hæver du `VERSION`, oprettes også en udgivelse med zip. Husk at hæve `VERSION` og skrive i `CHANGELOG.md` ved hver ændring. Fra og med 0.5.1 henter Dockhand de færdige pakker i stedet for at bygge selv (se Opdatering i Dockhand).

## Sange fra en anden container eller mappe
Sæt `IMPORT_DIR` i Dockhand til den mappe på nuc14, hvor sangene ligger (samme sti, som den anden container bruger som bind mount). Mappen vises i studiet som importmappen, kun med læseadgang. Under Admin, Sange trykker du "Hent fra importmappen". Studiet kopierer filerne og ændrer ikke originalerne. Ligger sangene på nuc10, skal mappen først gøres tilgængelig på nuc14 (fx NFS eller SMB-deling monteret på nuc14), eller kopieres derover én gang.

## MeTube på samme server (valgfri)
Sæt i Dockhand: `COMPOSE_PROFILES=metube` og `METUBE_URL=http://<nuc14-ip>:8081`, og redeploy. Så starter MeTube ved siden af studiet og lægger sine videoer i undermappen `metube` i importmappen (`IMPORT_DIR`). Opret den først én gang på serveren (SSH): `sudo mkdir -p /srv/music-studio/import/metube && sudo chmod 777 /srv/music-studio/import/metube`, og redeploy. Studiet kigger i mappen hvert 5. minut (`AUTO_IMPORT_MINUTES`) og henter nye sange af sig selv. Filer, der stadig hentes eller er under 90 sekunder gamle, springes over. Under Admin, Sange vises et link til MeTube. MeTube har ingen login, så brug den kun på hjemmenetværket. Vælg mp4 som format i MeTube, og giv gerne filen formen `Kunstner - Titel`. Originalerne i MeTubes mappe bliver liggende, så sangene fylder dobbelt, medmindre du sætter `IMPORT_CLEANUP_HOURS` (fx 24) i Dockhand. Så sletter studiet én gang i døgnet de filer i `metube`, som det allerede har hentet ind og som er mindst så gamle. Andre mapper og filer, der ikke er hentet ind, røres aldrig. Filer, der blev hentet ind før version 0.6.1, regnes ikke som hentet ind og bliver liggende.

## Jottacloud-backup (valgfri)
På en pc med rclone: `rclone config`, nyt remote af typen `jottacloud`, log ind med token fra Jottacloud. Kopiér den fil, der oprettes (`rclone.conf`), til serveren, fx `/opt/music-studio/rclone.conf`. Sæt så i Dockhand: `RCLONE_CONF=/opt/music-studio/rclone.conf` og `BACKUP_REMOTE=<remote>:music-studio`. Backuppen er ikke krypteret (bevidst valg). Test gendannelse efter `docs/GENDANNELSE.md`.

## Kør lokalt til udvikling
```
cd app
pip install -r requirements.txt
STUDIO_DATA=./devdata ADMIN_PASSWORD=et-langt-kodeord COOKIE_SECURE=0 uvicorn studio.asgi:app --port 8099
```
Kræver ffmpeg. Test: `pytest tests`. Mikrofon virker kun på `localhost` eller https.

## Sikkerhed kort
Admin-login med scrypt-hash, begrænsning af loginforsøg, signeret cookie (HttpOnly, Secure, SameSite), header- og oprindelseskontrol på alle ændringer, CSP, `noindex`. Børneprofiler er uden kode som standard; en admin kan give en profil en PIN (4 til 6 cifre). Optagelser, mix og eksport kan kun åbnes af en valgt profil eller admin, og kun ejeren eller en admin kan ændre dem. Appens beholder kører uden nye rettigheder og med få kapabiliteter. Auditlog uden persondata (kun profil-id'er). Ingen sletning sker uden bekræftelse, og sange, der bruges af optagelser, kan ikke slettes.

**MeTube har ingen login.** Hold den på hjemmenetværket. Læg den aldrig bag Cloudflare Tunnel, Tailscale Funnel eller en åben port uden login foran.

## Data og privatliv
Alt ligger på serveren i `DATA_DIR`: `samples` (sange), `recordings` (optagelser), `projects` (sangenes indstillinger), `exports` (gemte sange), `backups` og `state` (profiler, log). Alle på hjemmenetværket, der vælger en profil, kan lytte til alle sange. Intet forlader huset, medmindre du slår Jottacloud-backup til. Der er ingen statistik eller eksterne skrifttyper, og kun to cookies: admin-login og valg af profil. En profil slettes med alle sine optagelser under Admin, Profiler. `DRAFT_CLEANUP_DAYS` sletter automatisk kladder, som ikke er gemt (0 = slået fra). Sikkerhedskopier indeholder også slettede optagelser, indtil de er rodet ud (de nyeste 7 gemmes). Se også Admin, Data.

## Musik og rettigheder
Musik og videoer i studiet er til privat brug i hjemmet. Den, der lægger dem ind, har ansvaret for, at det må bruges sådan. Del ikke færdige sange offentligt, hvis de bygger på andres musik.

## Profiltyper
Studie (alt), Let (kun Syng, Lav et beat og Mine sange, med store ikoner og få valg) og Kun karaoke. Sættes under Admin, Profiler.

## Udseende: Leg, Studio og Pro
Udseendet følger saem-design-kids og er en præference pr. profil, adskilt fra profiltypen. Standard: Let giver Leg, Kun karaoke giver Studio, Studie giver Klassisk. Admin vælger under Profiler, og barnet kan selv skifte under Udseende i toppen. Stil ændrer aldrig, hvad profilen må. Knappen Ro slår bevægelse fra. Ingen tredjepartsskrifter, ingen sporing.

## Test og kvalitet
`pytest tests` kører API-tests, en rettighedsmatrix (ingen, barn A, barn B, karaoke, admin) og lydmålinger for alle beat-stilarter og instrumenter. Lydmålinger erstatter ikke at lytte: brug Admin, Lydtest efter hver ny version.

## Musikvideoer med sangstemme
Læg en musikvideo ind som en hvilken som helst sang. På optagesiden vælger man Med original (man hører sangeren og synger med) eller Kun musik (sangstemmen dæmpes automatisk). Lydfiler, der allerede er uden stemme (fx fra karaoke-mappen), bruges med Med original.

## Lav et beat
På forsiden: Lav et beat. Vælg tempo, syng til klikket, og tryk Stop. Studiet finder tonearten ud fra stemmen og foreslår ni beats i samme toneart og tempo. På siden med forslag kan du slå instrumenter til og fra: trommer, flere trommer, synth-bas, elektrisk bas, elektrisk guitar, almindelig guitar, dakke dak-bas, beatbox og akkorder. Hør dem sammen med stemmen, og tryk Brug det her beat. Beatet bliver en sang, og stemme og musik kan ændres som sædvanligt.

## Pad-studiet
Siden Pads og loops (Studie og Let) er et lille samplerstudie i browseren: 16 pads i fire banker, optagelse og upload, otte mikrofoneffekter, sekvenser med op til 32 trin og otte mønstre, og en Perform-visning. Lyde ligger i et fælles bibliotek under `samples/pads/` og tages med i backup. De indbyggede trommelyde er CC0 (se `app/studio/kit/LICENSE-SAMPLES.md`), resten er syntetiseret i serveren. Karaoke-profilen har ikke adgang.

## Mapper, genre og søgning
På sangvalget kan man søge, sortere (titel, kunstner, genre, nyeste) og filtrere på genre og mappe. Mapper laves og bruges kun af en admin (knappen Mapper ved en sang); profiler kan se og filtrere på dem. Genre og type (karaoke, original, cover, lyrics) sættes af en admin under Admin, Sange, eller med CSV. Knapperne Farve og Fuld skærm sidder i toppen.

## Karaokeprofil og touch
Under Admin, Profiler kan en profil sættes til Kun karaoke: den ser kun sangvalget (med søgning, type og genre) og Syng med. Hele løsningen er lavet til touch med store tryk-flader, store skydere og skærmen tændt, mens man synger.

## Masseopdatering med CSV
Under Admin, Sange: Hent alle sange som CSV, ret i Excel, og vælg Opdatér fra CSV. Tagget (sangens id) i første kolonne må ikke ændres. Du ser alle ændringer, før de gemmes. Filer, der er gemt fra Excel som CSV med danske tegn, kan læses.

## Opdatering i Dockhand
Stakken henter færdige images fra GitHub Packages (`music-studio-app` og `music-studio-backup`, tag `latest`) og bygger ikke selv.
1. Push til GitHub med GitHub Desktop, og vent på grøn Actions. Pakkerne bygges dér.
2. I Dockhand: tryk **Update** på stakken. Dockhand henter de nye images og starter de containere, der er ændret.
3. Tjek versionen under Admin, Overblik.

Første gang efter 0.5.1 skal stakken have den nye compose-fil fra Git. Tryk Pull eller Sync på stakken i Dockhand (eller Redeploy én gang), og derefter er Update nok. Update henter kun nye images. Ændres der noget i selve compose-filen eller i miljøvariablerne, skal compose-filen hentes fra Git igen.

Pakkerne skal kunne hentes uden login. Er de private, fejler Update med 401. Vælg én af to veje:
- Gør begge pakker offentlige: GitHub, Din profil, Packages, vælg pakken, Package settings, Change visibility, Public. Gør det for både `music-studio-app` og `music-studio-backup`. Der ligger ingen hemmeligheder i imaget.
- Eller giv Dockhand adgang: Settings, Registries, tilføj `ghcr.io` med dit GitHub-brugernavn og et token, der kun har læseadgang til pakker (read:packages).

Vil du fastholde en bestemt version, sæt `APP_VERSION` i Dockhand (fx `0.5.1`). Fjern den igen for at følge `latest`. Skal der bygges lokalt i stedet: `docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build`.
