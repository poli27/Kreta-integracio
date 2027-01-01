# Ellenőrzés – kiadási jelölt

- 7 célzott Python teszt sikeres (saját súlyozás, rövidítések/tanár, naptári duplikátum és bizonytalanság, fogadóóra, üzenetszűrés és olvasatlan elem részletes lekérésének tiltása). A helyi tesztkörnyezet HA 2026.2.3 könyvtárat használ; a hálózat csak loopbackre engedélyezett, minden KRÉTA-válasz fixture/mock.
- Node frontend contract: mind a hat nézet generikus szerepkörös entitásleképezése, két fiktív profil izolációja, címzett hiánya esetén nincs fallback, natív áttekintés és egyetlen gyermekválasztó; tesztmód nincs a kiadásban.
- Python compileall, Node syntax, Git diff --check: sikeres.
- A teljes upstream HA pytest plugin a Windows környezetben a POSIX `fcntl` hiánya miatt nem tudott elindulni. A teljes Linux CI-t publikálás előtt/után még futtatni kell.
- A telepített helyi elődön HA Core 2026.12.4-ben a fenti adatlekérdezések és nézetek működését ellenőriztük; az új hordozható kiadás friss, idegen HA telepítésen még nem volt kipróbálva. Ez a csomag nem tartalmaz valódi tesztadatot, csak mesterséges fixture-öket.

Parancsok (Linux, Python 3.13):
```sh
python -m pip install -r requirements-dev.txt -r requirements-ha.txt
pytest
node scripts/test_frontend.cjs
```
