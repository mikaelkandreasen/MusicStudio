# Gendan fra backup

Backup tages hver nat kl. 03 som `DATA_DIR/backups/music-studio-ÅÅÅÅMMDD-TTMM.tar.gz`. De 7 nyeste beholdes. Med `BACKUP_REMOTE` sat kopieres de også til Jottacloud.

## Hurtig kontrol i Admin
Under Admin, Overblik: tryk Kontrollér seneste backup. Studiet åbner den nyeste fil, læser den hele igennem og tjekker, at mapperne state, samples, projects og recordings er med. Det beviser, at filen kan læses, ikke at en gendannelse er øvet. Gør derfor også testen herunder én gang.

## Test af gendannelse (gør det én gang, før du stoler på den)
1. Hent en backupfil (fra `DATA_DIR/backups` eller Jottacloud).
2. Pak den ud i en tom midlertidig mappe: `mkdir /tmp/restore-test && tar xzf music-studio-*.tar.gz -C /tmp/restore-test`
3. Tjek at mapperne `state`, `samples`, `projects`, `recordings` findes, og at `state/db.json` kan åbnes.

## Rigtig gendannelse
1. Stop stakken i Dockhand.
2. Flyt den nuværende `DATA_DIR` til et andet navn (slet den ikke).
3. Opret en ny tom `DATA_DIR`, og pak backuppen ud i den: `tar xzf <fil> -C <DATA_DIR>`
4. Start stakken. Tjek under Admin, Overblik, at antal sange og optagelser stemmer.
5. Slet først den gamle mappe, når alt er bekræftet.

Glemt adgangskode: sæt `RESET_ADMIN_PASSWORD=1` og en ny `ADMIN_PASSWORD` i Dockhand, deploy, og fjern `RESET_ADMIN_PASSWORD` igen.
