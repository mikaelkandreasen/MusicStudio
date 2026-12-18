# Gennemgang mod skills (version 0.10.0)

Gennemgangen er lavet 18. december 2026 med skillernes egne tjek (`check_brand.py`, `check_repo_license.py`, `check_kids.py`, `check_admin.py`) og en manuel gennemgang af tjeklisterne. Status: Ok, Delvis, Mangler, Fravalgt.

## saem-design-kids

| Punkt | Status | Note |
|---|---|---|
| Tre stile Leg, Studio, Pro, aldrig kaldt børn/teen i brugerfladen | Ok | Plus Klassisk, studiets eget udseende |
| Stil er præference, kan skiftes begge veje, ikke adgang | Ok | Test: `test_profile_style_defaults_and_access_independent` |
| Tokens og størrelser (20/17/16 px, 64/52/44 px) | Ok | Målt i Chrome på forside og sangvalg |
| Hjem og Tilbage altid synlige i Leg, tre valg på forsiden | Ok | |
| Én primær knap pr. skærm i Leg | Delvis | Gælder forside og navigation. Optage- og resultatsider har flere knapper, som hører sammen |
| Sprog i Leg (korte sætninger, "Prøv igen", konkret ros) | Delvis | Forside, fejl, sletning og første sang er omskrevet. Mange tekster på resultatsiden er stadig skrevet til alle |
| Mikrofon forklaret før browseren spørger, synlig optageindikator | Ok | |
| Reduceret bevægelse og Ro | Ok | |
| Belønninger uden streaks og tilfældighed | Ok | Klistermærke første gang, mål i Studio, intet i Pro |
| Ingen reklamer, sporing, eksterne skrifter | Ok | `check_kids.py`: 0 fejl, 0 advarsler |
| Voksenområde synligt for Leg | Ok | "Voksen? Se indstillinger" |
| Tidsgrænse, lydstyrkegrænse, Læs op | Mangler | I backlog |
| Fuld Studio-navigation med fortryd og tabbar | Delvis | Studio bruger samme sider som Klassisk med Studio-udseende |
| Pro: eksport af egne data | Mangler | I backlog |

## saem-design

| Punkt | Status | Note |
|---|---|---|
| Tokens, skrifter lokalt, logo fra fil | Ok | |
| `check_brand.py` | Delvis | 0 fejl uden for `tokens-kids.css`. Skillen siger selv, at tjekket ikke kender de glade farver |
| `check_repo_license.py` | Ok | 0 fejl |
| Ingen skygge, gradient, emoji | Ok | |
| Ingen udråbstegn i Klassisk, Studio og Pro | Ok | Leg bruger dem ikke heller |

## saem-admin

| Punkt | Status | Note |
|---|---|---|
| Login, rate limit, cookie, CSRF, sikkerhedshoveder | Ok | `check_admin.py` |
| Helbred, auditlog, version, login-historik | Ok | |
| Backup og gendannelsestest | Ok | Knap i Admin. Selve gendannelsen er ikke prøvet på NUC14 |
| Tofaktor | Fravalgt | Studiet er kun på hjemmenetværket. Tag det op, hvis det åbnes mod internettet |
| Erstat browserens `prompt` med dialog | Ok | Ændret i 0.10.0 |
| Containere kører som almindelig bruger | Delvis | Appen dropper til bruger 10001 i `entrypoint.sh`, så tjekkets fund er en delvis falsk alarm. Caddy og backup kører stadig som root. Ikke prøvet i Docker |
| HEALTHCHECK på caddy og backup | Mangler | Appen har. Kan ikke prøves uden Docker |
| Fastlåst version på MeTube og egne images | Delvis | `APP_VERSION` kan sættes i Dockhand. MeTube bruger `latest` |
| Persondata-værktøj | Delvis | Sletning af profil med optagelser findes. Eksport pr. profil mangler |
| Log alle enheder ud | Mangler | I backlog |

## github-zip-release

| Punkt | Status |
|---|---|
| Komplet zip med `.git`, version i filnavn, standalone, origin bekræftet | Ok |
| `main` sporer `origin/main`, `core.filemode false`, gc og fsck, ingen hemmeligheder sporet, ingen Windows-kollisioner | Ok, tjekkes ved pakning |
| Actions bygger image og opretter release | Ikke prøvet her |

## Ikke afprøvet
Docker-build, GitHub Actions, Dockhand, MeTube, rigtig mikrofon, lydkvalitet og børns oplevelse af stilene.
