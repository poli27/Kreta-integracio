# Ellenőrzés – kiadási jelölt

- Teljes Linux HA tesztcsomag: **211 sikeres teszt**, 95% ág- és utasításlefedettség (90% minimum teljesült). CPython 3.13.5, HA 2026.2.3, pytest-homeassistant-custom-component 0.13.316; a hálózat csak loopbackre engedélyezett, valamennyi KRÉTA-válasz fixture/mock. A tesztek ellenőrzik a súlyozást, rövidítéseket, tanárt, naptári duplikátumokat, külön gyerekentitásokat, a csak olvasó e-ügyintézés GET-útvonalait, az olvasatlan üzenet részletes lekérésének tiltását, valamint hibás/üres válaszok és HTTP 400 fogadóóra-kezelést.
- Automatikus telepítés: 9 új teszt a valódi HA 2026.2.3 LovelaceYAML és frontend panel API-jával, mockolt statikus HTTP-regisztrációval; hat nézet, közös gyermekprofil-életciklus, konfliktus és idegen panel megőrzése, beépített YAML alternatíva, hiba esetén visszavonás. HA Core 2026.12.4 pontos forrásában ellenőrzött kompatibilis konstruktor és panel API, de ezen a verzión nem futott élő automatikus telepítés.
- Napi naptár: három új teszt, köztük valódi HA config entry setup két fiktív gyermekkel, entity registry, `calendar.get_events` és `/api/calendars` REST-hívások. Ellenőriztük a napra eső all-day események határait, időrendjét, tanár/számonkérés jelölését, a részletes naptár elérhetőségét és meglévő láthatóságának megőrzését. A HA 2026.2.3/2026.12.4 pontos frontend forrásaiban a rejtett entitásokat a naptárnézet kiszűri; valódi havi grafikus render nem futott a CI-tesztben.
- Lokalizáció és első indítás: valódi HA config entry minden platformmal magyar, angol és angol tartaléknyelven; 21 entitás fordítása, változatlan új/régi entity_id, egyéni név és felhasználói terület megőrzése, eszköz URL és modell, gépi mértékegység/állapot és fordított feliratok. Determinisztikusan késleltetett bináris szenzor platformnál az első hiányos profil-role-map automatikus helyi újraírása tesztelt.
- Házi feladatok: 1–4 hetes pontos időszakhatárok; stabil UID szerinti duplikátumvédelem; HTTP 400 és hibás részlekérés mellett valódi HA első setup, negyedik heti naptáresemény, hibás házi szenzor nem nulla; explicit HTTP 401/403 hitelesítési hiba újrahitelesítést kér. A beépített HA Jinja motorral ellenőrzött eltérő hibás/üres sikeres dashboard megjelenítés.
- Node frontend contract: mind a hat nézet generikus szerepkörös entitásleképezése, két fiktív profil izolációja, címzett hiánya esetén nincs fallback, natív áttekintés és egyetlen gyermekválasztó; tesztmód nincs a kiadásban.
- Python compileall, Node syntax, Git diff --check: sikeres.
- A Windows HA pytest plugin nem támogatja a platformot (`fcntl` hiányzik); ezt elkülönített Linux környezetben sikeresen kiváltottuk. A GitHub Actions test/hassfest/HACS ellenőrzései ezt a privát kiadási jelöltet még nem futtatták; publikálás előtt külön meg kell várni.
- A telepített helyi elődön HA Core 2026.12.4-ben a fenti adatlekérdezések és nézetek működését ellenőriztük; az új lokalizációt és a négyhetes javítást fizikai HA 2026.12.4 rendszeren még nem telepítettük és grafikus UI-n nem ellenőriztük; a jelen kiadási jelölt privát. Ez a csomag nem tartalmaz valódi tesztadatot, csak mesterséges fixture-öket.

Parancsok (Linux, Python 3.13):
```sh
python -m pip install -r requirements-dev.txt -r requirements-ha.txt
coverage run -m pytest --allow-hosts=127.0.0.1,::1
coverage report
node scripts/test_frontend.cjs
```
