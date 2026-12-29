# Ændringslog

## 0.11.0 – 29. december 2026
Pad-studiet: lav loops og beats med indbyggede lyde, egne optagelser og uploadede filer. Afprøvet med automatiske tests og i Chrome (optagelse med falsk mikrofon, sekvens, mix-ned, Let og Karaoke); Docker, rigtig mikrofon og lydkvalitet kan jeg ikke prøve eller lytte til her.

Nyt
- Siden Pads og loops (Studie, Let og admin; Karaoke-profilen kan kun synge). Tre faner: Sample, Sekvens og Perform.
- Sample: 4 x 4 pads i banker A til D med bølgeform, optag med mikrofon (niveauprikker), hent en lydfil, otte mikrofoneffekter (vibrato, robot, rum, bit-lyd, ekko, op, ned, sav), volumen, tone og balance pr. pad, afspilning én gang, loop eller hold, og valgfrit følg tempoet.
- Rediger lyd: beskær, vend, normalisér, tone ind og ud, effekter, fortryd og gem som ny lyd.
- Sekvens: 16 eller 32 trin, otte mønstre, sving, tempo, optag mens du spiller, og en række af mønstre.
- Perform: store pads, mønsterskift ved næste runde og tastatur (1234 qwer asdf zxcv, mellemrum starter).
- Mix-ned i browseren: gem et loop i biblioteket, hent som wav eller hele rækken.
- Fælles lydbibliotek for alle profiler: egne optagelser, filer og loops. Man kan kun fjerne sine egne, og admin kan gendanne slettede.
- 55 indbyggede lyde: 16 CC0-trommelyde fra Karoryfer-samplene i Stargate Sample Pack (kit/LICENSE-SAMPLES.md) og resten syntetiseret i serveren (elektronisk, beatbox og toner).
- Beats gemmes automatisk. Andres beats kan høres og kopieres.
- Forsiden: Leg-profilens valg "Lav et beat" åbner nu pads. Studie får en flise.

## 0.10.1 – 18. december 2026
- Fuld skærm er nu en lille ikonknap (cirka en tredjedel af de andre knapper) yderst til højre i toppen, og den er synlig for alle profiler og stile, også før en profil er valgt. Den har tekst til skærmlæsere og som tooltip.

## 0.10.0 – 18. december 2026
Udseende efter saem-design-kids: Leg, Studio og Pro. Afprøvet med automatiske tests og i Chrome (alle tre stile, Ro, admin); Docker og lyd kan jeg ikke køre eller lytte til her.

Udseende
- Hver profil har en stil: Leg (stort og enkelt), Studio (mørkt, med egen farve), Pro (roligt, med flere værktøjer) eller Klassisk (studiets eget udseende). Standard følger typen: Let giver Leg, Kun karaoke giver Studio, Studie giver Klassisk. Admin kan vælge en anden under Profiler.
- Stil er udseende og ikke adgang. En Let-profil med stilen Pro kan stadig kun det, Let må. Barnet skifter selv under Udseende i toppen, begge veje, når som helst. Admin-siden har altid det almindelige udseende.
- Leg: tre store valg på forsiden (Optag, Lav et beat, Mine sange), Hjem og Tilbage altid synlige med tekst og ikon, trykflader på mindst 64 px, korte sætninger, fejlen "Det lykkedes ikke. Prøv igen.", "Vil du fjerne sangen? Så er den væk." med Behold og Fjern, og "Voksen? Se indstillinger" i stedet for Admin. Favoritter og seneste skjules på forsiden.
- Studio og Pro: trykflader på 52 og 44 px, egen accentfarve (fire eller seks at vælge imellem), og i Studio et synligt mål ("Mål: 3 sange. Du har 1.").
- Ro: en knap under Udseende slår al bevægelse fra. Siden følger også enhedens indstilling om mindre bevægelse.
- Mikrofonen forklares, før browseren spørger ("Appen skal høre dig, når du optager. Den gemmer kun det, du vælger at gemme."), og under optagelse vises en rød prik med teksten Optager.
- Første gemte sang giver et klistermærke i Leg og Studio. Ingen streaks, nedtællinger eller tilfældige belønninger. Pro viser ingen belønninger.
- Omdøb af profil bruger nu en dialog i stedet for browserens indbyggede prompt.

Backlog og dokumentation
- Nye punkter i backlogen fra gennemgangen mod skills: tidsgrænse pr. dag, fast øvre lydstyrke, Læs op, login-historik og Log alle enheder ud, tofaktor (fravalgt), eksport af egne data. Nye standardpunkter lægges til ved opdatering; dine egne ændringer røres ikke.
- docs/GENNEMGANG-SKILLS.md: gennemgang mod saem-design, saem-admin, saem-design-kids og github-zip-release.

Ikke afprøvet her: Docker-build, GitHub Actions, Dockhand, rigtig mikrofon og lyd, og hvordan børn faktisk oplever stilene.

## 0.9.0 – 18. december 2026
Stor udgivelse efter et eksternt review. Alt nedenfor er afprøvet med automatiske tests og i Chrome; lyd og Docker kan jeg ikke lytte til eller køre her (se bunden).

Sikkerhed
- Optagelser, mix, eksport og sangliste kan nu kun åbnes af en valgt profil eller en admin. Før kunne alle på nettet, der kendte et sang-id, hente dem. Enheden bærer profilen i en signeret cookie, så lyd og download virker.
- Valgfri PIN pr. profil (4 til 6 cifre). Admin sætter og fjerner den under Admin, Profiler. Børn skriver den på et stort tastatur. Forkert PIN tæller, og efter fem forsøg må man vente.
- Uploads kontrolleres: sange skal kunne læses af ffprobe og højst vare 30 minutter, optagelser skal være almindelig WAV.
- Beholderen med appen kører uden nye rettigheder og kun med de fire kapabiliteter, entrypoint skal bruge. Backup-beholderen får no-new-privileges.
- MeTube har stadig ingen login: der står nu en tydelig advarsel i README, compose, Admin, Overblik og ved import.
- Ny automatisk test af rettigheder: ingen profil, barn A, barn B, karaoke og admin mod de vigtigste kald.

Børn
- Tre profiltyper: Studie (alt), Let (kun Syng, Lav et beat og Mine sange, store ikoner og få valg) og Kun karaoke.
- Mikrofontest før første optagelse på en enhed, og en knap Test mikrofonen. Fejlbeskeder om mikrofon og netværk er skrevet på almindeligt dansk.
- Autosave: optagelsen gemmes i browseren, mens man synger. Hvis siden lukkes eller strømmen går, tilbydes optagelsen på forsiden og på optagesiden.
- Hør lidt: ved hver stemme kan man høre otte sekunder med ét tryk, før man vælger.
- Stemmer: Let-profiler ser tre stemmer side om side (Min stemme, Popstjerne, Robot). Alle ser en kort tekst om, at alle stemmer er gode.
- Favoritter (hjerte) og Seneste pr. profil, på sangvalget og på forsiden. Automatiske omslag til sangene i SAEM-farver.

Familie
- Familiealbum med alle gemte sange og store afspilningsknapper.
- Sanggave: send en sang til et familiemedlem med en hilsen. Den vises på modtagerens forside.
- Fortsæt på en andens sang: du får en kopi, originalen ændres ikke.
- Versioner: gem lyden som en version, hør den igen og gendan indstillingerne (stemme, musik, lydstyrke).
- Eksporten indeholder nu mappen Stems med stemmen og musikken hver for sig.

Drift
- Admin, Overblik viser nøgletal for de seneste 30 dage (optagelser, gemte sange, stemmer lavet, fejlede, gennemsnitstid) og en knap Kontrollér seneste backup (arkivet kan læses, og mapperne er der).
- Valgfri automatisk sletning af gamle kladder: `DRAFT_CLEANUP_DAYS` (0 = slået fra). Gemte sange røres aldrig.
- Slet en profil sammen med alle dens optagelser (med bekræftelse).
- Ny fane Lydtest: lytteliste pr. version og et demobeat pr. stil og instrumentvalg. Nye lydmålinger i testene (ingen NaN, klipning, tavshed). De fandt et forskudt nulpunkt i elbas og guitar, som er rettet.
- Ny fane Backlog: de ting, vi ikke bygger nu, med en enkel tilføjelse og en knap, der henter listen som en .md-fil til Claude.
- Ny fane Data: hvor data ligger, hvem der kan se hvad, og hvordan man sletter.
- Ny side Om Music Studio (link i bunden): hvem der har lavet det, version og licenser.
- Musik-note om privat brug i README og ved import.
- Rettet: enkelte sider viste teksten null, når man så andres sange.

Ikke afprøvet her: Docker-build, GitHub Actions, Dockhand, MeTube, rettigheder i beholderen med de nye kapabiliteter (hvis appen ikke starter, så fjern linjerne cap_drop og cap_add i compose-filen og skriv til mig), og selve lyden.

## 0.8.0 – 18. december 2026
- Ny stil i beat-generatoren: Dakke dak, med bum på hvert slag, klap på 2 og 4, åbne hi-hats og hårde rave-stød.
- Nye instrumenter, som kan slås til og fra: Dakke dak-bas (kort og tung bas mellem sparkene, bum-dak-bum-dak) og Beatbox (bum, pf, ts, klik, læbetrille og wub-bas). Dakke dak-bas, Synth-bas og Elektrisk bas afløser hinanden, så der kun spiller én bas ad gangen.
- Beatbox-lydene er lavet af computeren og er ikke indspillede stemmer. Jeg har målt, at hver lyd lander på det rigtige skridt i takten, men ikke hørt dem.

## 0.7.0 – 18. december 2026
- Beat-generatoren: på siden med beat-forslag kan man nu slå instrumenter til og fra og høre forskellen med det samme: Trommer, Flere trommer (crash, tamburin, shaker, spøgelsesnoder og tom-fills), Synth-bas, Elektrisk bas, Elektrisk guitar (forvrænget, med dæmpede og åbne akkorder), Almindelig guitar (strums og fingerspil) og Akkorder og keys.
- Elektrisk bas slår Synth-bas fra, og omvendt. Mindst ét instrument skal være med. Standard er som før: Trommer, Synth-bas og Akkorder og keys.
- Det valgte mix gemmes med sangen, og instrumenterne står i sangens titel, hvis det ikke er standardmixet.
- Alt er computerlavet og lyder som en demo. Jeg har ikke kunnet lytte til det, så toner og tempo er kun målt, ikke hørt.

## 0.6.1 – 17. december 2026
- Log ud ligger nu i topbjælken, så længe man er logget ind som admin. Versionen står i sidefoden, og under Admin, Version står hele ændringsloggen.
- Overblik opdaterer sig selv hvert 30. sekund, advarer ved 85 og 95 procent fuld disk, viser status for backup med tekst og viser de seneste fejl fra loggen.
- Ny knap Tag backup nu under Overblik. Backup-tjenesten tjekker hvert 20. sekund, om der er bestilt en, og tager ellers sin natlige backup som før.
- Valgfri oprydning af MeTube: sæt `IMPORT_CLEANUP_HOURS` (fx 24), så sletter studiet én gang i døgnet MeTube-filer, som det allerede har hentet ind og som er mindst så gamle. Det gælder kun undermappen `metube` i importmappen. Knappen Ryd MeTube-mappen nu findes under Overblik, når oprydningen er slået til. Slået fra som standard.
- Rettet: tallene ved Genre, Type og mapperne tæller nu ud fra de andre valg (søgning, mappe, genre, type), så de passer til listen. Bogstavknapperne viser kun de bogstaver, der findes i udvalget, og valg uden sange er gråede ud.
- MeTube henter nu til undermappen `metube` i importmappen. Opret den én gang på serveren (se README).

## 0.6.0 – 17. december 2026
- Ny type på hver sang: Karaoke, Original, Cover eller Lyrics. Typen vises som mærke på sangen, kan sættes under Admin, Sange og gættes ved import ud fra filnavnet (karaoke, lyrics, cover).
- Sangvalget (både Optag og Syng med) kan filtreres på type og sorteres efter type.
- CSV: ny kolonne type, og kolonnen for mapper hedder nu mappe (mapper og Foreslået mappe læses stadig). Mangler filen kolonnen tag, matcher studiet sangen på titlen. Står titlen flere gange, springes rækken over og kræver tag.
- Karaokeprofil: under Admin, Profiler kan en profil sættes til Kun karaoke. Den ser kun sangvalget og Syng med, uden optagelse, effekter, beats og Mine sange. Serveren afviser også optagelser og beats fra en karaokeprofil. Knappen Giv alle funktioner slår det fra igen.
- Mapper kan kun laves, omdøbes og slettes af en admin, og kun en admin lægger sange i mapper. Profiler kan se og filtrere på mapper.
- Voksen hedder nu Admin overalt.
- Touch: større tryk-flader (mindst 48 px), store skydere og felter, ingen hover-afhængighed, ingen utilsigtet zoom, bedre brug af tablet og liggende telefon, og skærmen holdes tændt under optagelse, syng med og beats.

## 0.5.1 – 17. december 2026
- Dockhand: stakken henter nu færdige images fra GitHub Packages (`ghcr.io/mikaelkandreasen/music-studio-app` og `-backup`, tag `latest`) og bygger ikke selv. Tryk Update i stedet for Redeploy efter en push.
- Ny fil `docker-compose.build.yml` til at bygge lokalt, hvis det skulle blive nødvendigt. Actions kontrollerer begge compose-opsætninger.
- Nyt valgfrit `APP_VERSION` til at fastholde en bestemt version. Standard er latest.

## 0.5.0 – 17. december 2026
- Masseopdatering med CSV: Voksen, Sange har to nye knapper. Hent alle sange som CSV giver en fil, der åbner i Excel (semikolon, UTF-8). Ret i filen, og vælg Opdatér fra CSV.
- Hver række har kolonnen tag, som er sangens id. Studiet bruger tagget til at finde den rigtige sang, også hvis titlen ændres. Kolonnerne titel, kunstner, genre, mapper (flere skilles med |), toneart og dur_mol kan rettes. Varighed og fil er kun til læsning.
- Før noget gemmes, vises en forhåndsvisning med alle ændringer, nye mapper og fejl. Rækker med ukendt tag, ukendt genre eller ukendt toneart springes over. Tomme celler tømmer genre, kunstner og mapper. En tom titel ændrer ikke titlen.

## 0.4.0 – 17. december 2026
- Farveskift: knappen Farve i toppen skifter mellem navy og grøn (RAL 6020 og 6018), efter SAEM-designet. Valget huskes i browseren og virker i både lys og mørk tilstand.
- Fuld skærm: knappen i toppen skifter til fuld skærm og tilbage (skjult i browsere, der ikke understøtter det).
- Mapper: alle profiler kan lave mapper og lægge sange i dem med knappen Mapper ved hver sang. Mappen kan omdøbes og slettes af den, der lavede den, eller af en voksen. Sangene bliver i studiet, når en mappe slettes.
- Søgning og sortering: søg på titel, kunstner og genre, sortér efter titel, kunstner, genre eller nyeste, og filtrér på genre og mappe. Listen deles op under kunstner eller genre, og bogstav-knapperne følger sorteringen. Valget huskes.
- Genre: nyt felt på hver sang (Pop, Rock, Metal, Klassisk, Hiphop, Country, Jazz, Dance, Disco, Børnesange, Julesange, Musical, Dansk, Andet). Voksne sætter den under Voksen, Sange. Findes der en genre i filens egne oplysninger, bruges den ved import, når den kan genkendes.
- Logoet i toppen vises nu også i lys tilstand.

## 0.3.0 – 17. december 2026
- Nyt: Lav et beat. Man vælger et tempo, synger til et klik (først fire indtællingsklik) og trykker Stop. Studiet finder toneart ud fra stemmen og vælger de akkordrækker, der passer bedst.
- Otte beat-forslag at høre sammen med stemmen: Pop, Dance, Hiphop, Ballade, Lo-fi, Rock, Disco og Trap. Beatene er syntetiske og lyder som en demo.
- Det valgte beat bliver til en sang i sangoversigten, så den kan synges igen. Auto-Tune bruger den fundne toneart, og de 16 stemmer og 10 musikvalg virker oven på beatet.

## 0.2.0 – 17. december 2026
- Musikvideoer med sangstemme kan synges med: videoen vises, mens man synger.
- Nyt valg på optagesiden: Med original (man hører sangeren) eller Kun musik (sangstemmen dæmpes). Valget følger sangen ind i den færdige mix.
- Kun musik fjerner det, der ligger i midten af stereobilledet, og beholder bassen. Det virker bedst på pop og rock i stereo, og efterlader rester af stemmen på nogle sange. Mono-filer afvises. Lydfiler, der allerede er uden stemme, skal bruge Med original.

## 0.1.9 – 17. december 2026
- 10 nye stemmer: Kirkekor, Bjergtop, Dyb monster, Egern, Gammel telefon, Gammel radio, Stadion, Drømmende, Tre stemmer (harmoni) og Opera.
- 10 valg til musikken: Som den er, Stor sal, Ekstra bas, Under vand, Lille radio, Lo-fi, Bred lyd, Stemmen i front (musikken dukker), Toneart ned og Toneart op (Auto-Tune følger med).
- Resultat og afspiller ligger nu øverst på siden, og siden ruller derop, når man vælger noget nyt.

## 0.1.8 – 17. december 2026
- Rettet: tallet fra nedtællingen (1) blev stående over videoen under optagelse. Elementer med `hidden` blev vist, fordi stilen satte `display`. Nu skjules de altid.

## 0.1.7 – 17. december 2026
- Valgfri MeTube-tjeneste i stacken (`COMPOSE_PROFILES=metube`), der deler importmappe med studiet.
- Automatisk import af nye sange hvert 5. minut; halvt hentede filer (`.f137.mp4`, `.part`) og filer under 90 sekunder gamle springes over.
- Link til MeTube under Voksen, Sange.

## 0.1.6 – 17. december 2026
- Ny valgfri indstilling `IMPORT_DIR`: monterer en mappe fra serveren (kun læsning) som importmappe, fx en anden containers sangmappe.
- Entrypoint stopper ikke længere, hvis en skrivebeskyttet mappe ikke kan få nyt ejerskab.

## 0.1.5 – 17. december 2026
- Caddy: spring Caddys egen DNS-propagationstest over (`propagation_timeout -1`, 30 sekunders ventetid). Rettet fejlen "timed out waiting for record to fully propagate" på nuc14.

## 0.1.4 – 17. december 2026
- Sikkerhed: backup-containeren bruger nu `rclone/rclone:1.76` (før 1.68). Siden 1.68 er der rettet en lang række sikkerhedsfejl i rclone og i Go, som rclone er bygget med.

## 0.1.3 – 16. december 2026
- Caddy bygges ikke længere på serveren (xcaddy fejlede i Dockhand). Der bruges det færdige image `ghcr.io/caddybuilds/caddy-cloudflare:2`. Pakkebygningen på GitHub omfatter kun app og backup.

## 0.1.2 – 16. december 2026
- Rettet: `pyworld` kræver `pkg_resources`, som mangler i nyere setuptools. `setuptools<81` er nu fastsat, så både tests på GitHub og Docker-imaget kan starte.

## 0.1.1 – 16. december 2026
- GitHub Actions: tests ved hver push, Docker-pakker (app, caddy, backup) til GitHub Packages og automatisk udgivelse med zip, når `VERSION` er hævet.

## 0.1.0 – 16. december 2026
Første version til test med et barn.
- Børneflow: vælg profil, vælg sang, optag med nedtælling, vælg stemme, lyt, gem, hent.
- Auto-Tune bagefter optagelsen (rå stemme gemmes uændret): Natural, Popstjerne, Robot, T-Pain, Rumvæsen og Ren stemme.
- Syng med uden optagelse. Mine sange og familiens sange.
- Voksen: login, profiler, sange (upload, importmappe, omdøb med filnavn, toneart), mikrofonvalg (også to mikrofoner), synk-justering, log, overblik, skift adgangskode.
- HTTPS via Caddy og Cloudflare DNS-01 (ingen lyd gennem Cloudflare). Nattelig backup med valgfri kopi til Jottacloud.
