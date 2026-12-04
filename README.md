# Geo-app

En webbapp för att öva geografi på kartan.

- **Sverige:** landskap, städer och sjöar
- **Världsdelar** (Europa, Asien, Afrika, Nordamerika, Sydamerika, Oceanien): länder, huvudstäder och haven runt varje världsdel
- **Världskartan:** kontinenterna och de fem världshaven
- **Flaggor:** alla länders flaggor, per världsdel (gissa landet, välj rätt flagga eller skriv landets namn)
- Tre sätt att öva: *Vad är markerat?* (fyra alternativ), *Hitta på kartan* (tryck på rätt ställe) och *Skriv namnet*
- Kartan går att zooma (två fingrar eller knapparna) och man kan trycka på kartan för att se vad saker heter
- Det du svarar fel på kommer tillbaka oftare. Kartan färgas efter hur bra du kan varje del.
- Fungerar offline och kan läggas på hemskärmen (Safari → Dela → Lägg till på hemskärmen)

Appen ligger i `public/` och publiceras med Netlify. Inga byggsteg behövs.

## Profiler och synk

Samma upplägg som Kana-app: familjemedlemmar har egna profiler med en fyrsiffrig PIN-kod, och framstegen sparas på servern (Netlify Blobs) så att de följer med mellan enheter.

- Serverkoden finns i `netlify/functions/api.mjs` (alla anrop under `/api/`).
- För att skapa, byta PIN på eller ta bort profiler krävs huvudlösenordet.
- Huvudlösenordet sätts som miljövariabeln **`MASTER_PASSWORD`** i Netlify (Project configuration → Environment variables, scope: Functions). Det ska aldrig skrivas in i koden, eftersom repot är publikt.
- Profilerna är separata från Kana-appens (egen lagring), så de behöver skapas en gång till här.

## Kartdata

Kartorna i `public/maps/` byggs med `tools/build_maps.py` (Python 3, inga extra paket) från:

- [Natural Earth](https://www.naturalearthdata.com) – länder, sjöar, hav och städer (public domain)
- [svenska-landskap](https://github.com/perliedman/svenska-landskap) – Sveriges landskap, byggt på Lantmäteriets distriktskarta (CC0)

Flaggorna i `public/flags/` kommer från [flag-icons](https://github.com/lipis/flag-icons) (MIT-licens) och kopieras med `tools/build_flags.py`.

Svenska namn på länder, huvudstäder, sjöar och hav finns i `tools/places.py`.

`tools/build_preview.py` gör en fristående HTML-fil med alla kartor inbakade, för att testa appen utan server.
