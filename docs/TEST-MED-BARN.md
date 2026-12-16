# Test med et barn

Mål: ét barn kan selv optage en sang, vælge en stemme og høre resultatet uden hjælp. Afsæt 20 minutter.

## Før barnet kommer (voksen, ca. 10 minutter)
1. `https://studio.saem.dk` åbner uden advarsel i Chrome på Windows-pc'en. Hængelåsen er lukket.
2. Voksen, Log ind. Oversigten viser ledig plads og version.
3. Profiler: opret barnets profil.
4. Sange: læg 2–3 karaokefiler ind (mp4). Tjek at titel og kunstner er rigtige.
5. Mikrofon: vælg mikrofonen. Sig noget. Søjlen skal bevæge sig, men ikke ramme toppen.
6. Sæt kablede høretelefoner i. Uden dem bliver optagelsen rodet.
7. Prøvekørsel: optag 20 sekunder selv. Lyt: er stemmen sammen med musikken? Hvis stemmen er for sen, så skru "Synk-justering" op i trin på 20–40 ms og prøv igen. For tidlig: skru ned. Bluetooth kræver ofte 150–300 ms.

## Med barnet (barnet styrer)
- [ ] Barnet vælger sin profil.
- [ ] Barnet finder en sang ved at søge eller vælge bogstav.
- [ ] Barnet trykker Start, og nedtællingen giver tid til at gøre sig klar.
- [ ] Barnet synger hele sangen, eller trykker Stop.
- [ ] Barnet vælger mindst tre stemmer og lytter. Notér hvilken der er bedst.
- [ ] Barnet gemmer sangen og giver den et navn.
- [ ] Voksen henter mp3 og zip. Filerne kan afspilles på telefonen.

## Notér
| Spørgsmål | Svar |
|---|---|
| Forstod barnet knapperne uden hjælp? | |
| Hvor lang tid fra tryk på Start til lyd? | |
| Hvor lang tid tog det at lave en stemme? | |
| Lød stemmen rigtig? Hvilken effekt var bedst? | |
| Var synk i orden (ms justering)? | |
| Hvad var forvirrende eller kedeligt? | |

## Hvis noget går galt
| Problem | Løsning |
|---|---|
| Siden åbner ikke | AdGuard: rewrite for `studio.saem.dk` til `192.168.1.235`. Pc'en skal bruge AdGuard som DNS. Ryd DNS-cache: `ipconfig /flushdns`. |
| Advarsel om certifikat | Caddy har ikke fået certifikat. Se Caddys log. Tjek Cloudflare-tokenet (kun Edit zone DNS for saem.dk). |
| Browseren spørger ikke om mikrofon | Tryk på hængelåsen, Webstedsindstillinger, Mikrofon: Tillad. |
| Optagelsen er stille | Voksen, Mikrofon: vælg anden enhed. Tjek Windows, Lyd, Optagelse. |
| Stemmen bliver tynd og telefonagtig | Bluetooth-headset. Brug kabel eller computerens mikrofon. |
| Ekko eller dobbelt stemme | Ingen høretelefoner. Sæt dem i. |
| Effekten tager lang tid | Forventet: omtrent 1/5 af sangens længde. En sang på 3 minutter tager under et minut. |
