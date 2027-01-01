# KRÉTA integráció

Nem hivatalos, **csak olvasó** Home Assistant integráció. A projekt a [majorcs/kreta-homeassistant](https://github.com/majorcs/kreta-homeassistant) 2026.09.16.4 kiadásának (5004a38) továbbfejlesztése; MIT licenc, eredeti szerző: Csaba Major. Nem áll kapcsolatban a KRÉTA üzemeltetőjével.

## Mit tud?

- Gyermekenként külön helyi HA-naptár: órarend, tanár és helyettesítő tanár, bejelentett számonkérések. A biztosan egyező számonkérés az órához kerül; a bizonytalan időpontú külön egész napos esemény. Nem szinkronizál Google Naptárba.
- Fix hétfő–péntek órarend, feloldott ismert tantárgyrövidítések, súlyozott évközi jegy- és százalékátlag. 100% egyszeres, 200% kétszeres, 0% nem számít; hiányzó súly esetén nincs találgatott átlag.
- Házi feladatok, tanévi események, beérkezett üzenetek, folyamatban lévő e-ügyek és fogadóórák. Az üzeneteknél a már olvasott elemek teljes szövege jelenhet meg; az olvasatlanoknál csak a listából kapott előnézet, soha nem jelölünk olvasottnak.
- Magyar, natív masonry elrendezésű KRÉTA dashboard; több külön integrációs bejegyzés esetén gyermekválasztó, egy gyermeknél rejtve. A megfelelő entitásokat a rendszer automatikusan a választott profilhoz rendeli.

## Telepítés

**HACS (Marketplace):** a közzétett tárolót egyedi tárolóként, *Integration* kategóriában add hozzá. Telepítsd a KRÉTA integrációt és indítsd újra a HA-t. Kézzel a `custom_components/kreta` mappát kell a HA konfigurációs könyvtárába másolni. A meglévő `kreta` domain miatt régi változatról mentés után frissíts, ne telepítsd párhuzamosan.

Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → KRÉTA. Add meg a saját gyermeked intézményazonosítóját és saját KRÉTA-fiókadatait. További gyermeknél új integrációs bejegyzést hozz létre. A HA saját Naptárában az alapértelmezett engedélyezett gyermeknaptár automatikusan megjelenik; a frissítési és előretekintési időszak az integráció beállításában változtatható.

### KRÉTA menüpont és dashboard (egyszeri beállítás)

1. Másold a telepített `custom_components/kreta/frontend/kreta-dashboard.js` fájlt a HA konfigurációs könyvtárában `www/kreta/kreta-dashboard.js` helyre.
2. Beállítások → Irányítópultok → jobb felső menü → Erőforrások (szükség esetén haladó mód). Új JavaScript modul: `/local/kreta/kreta-dashboard.js`. Meglévő HACS-erőforrásokat ne törölj. YAML erőforrásmód esetén a meglévő erőforráslistához add ezt a modult.
3. Beállítások → Irányítópultok → Irányítópult hozzáadása → saját üres irányítópult. Név **KRÉTA**, URL **dashboard-kreta**, megjelenítés az oldalsávon, lehetőleg csak admin számára. Az új lap szerkesztésénél a *Nyers konfiguráció szerkesztője* menübe illeszd be a mellékelt `custom_components/kreta/frontend/dashboard.yaml` teljes tartalmát. A JSON alakzat érvényes YAML. Mentés után töltsd újra a böngészőt.
4. Nincs szükség egyedi entitásnevek cseréjére. A profil attribútuma a regisztrált, gyermekhez tartozó entitásokat szerepkör szerint azonosítja. Ha régi telepítésben JSON-szenzorok tiltva maradtak, engedélyezd gyermekenként a Timetable JSON, Grades JSON, Homework JSON, School Year Calendar JSON szenzorokat; ne engedélyezz más gyermekhez tartozó entitást helyettük.

Az oldalsáv telepítése egyszeri, dokumentált HA-konfiguráció; a csomag nem írja felül a többi irányítópultot és nem módosítja a `.storage` fájlokat. A nézet nem igényel card-mod vagy más külső frontend bővítményt.

## Adatvédelem és korlátok

A KRÉTA adatlekérése olvasó. A bejelentkezési/tokenfrissítési protokoll változatlan; üzenetjelölést, ügyintézést vagy fogadóóra-foglalást nem végzünk. A nézet saját HA-jogosultságait kell megfelelően beállítani, mert a futó HA rendszerben a saját gyermek adatai megjelennek. Az üzenet- és ügyrészletek, illetve a nagy JSON-attribútumok nem kerülnek a Recorder előzményekbe. A profil állapotának (név) vagy naptári adatoknak az előzményeit külön Recorder-szűréssel is kizárhatod. A hiányzó vagy hibás API-adatot hibaként jelöljük, nem nullaként. A fogadóóra API időszakos 400 hibánál szűrő nélküli GET-et használ; a visszaadott adatok nem feltétlenül fedik le az egész tanévet. A KRÉTA nem hivatalos API-ja változhat.

## Licenc

MIT – a teljes eredeti licenc és szerzői jogi közlemény a LICENSE fájlban maradt. Az eredeti projekt és a KRÉTA védjegyek a jogosultjaikhoz tartoznak.
