# KRÉTA integráció

Nem hivatalos, **csak olvasó** Home Assistant integráció. A projekt a [majorcs/kreta-homeassistant](https://github.com/majorcs/kreta-homeassistant) 2026.09.16.4 kiadásának (5004a38) továbbfejlesztése; MIT licenc, eredeti szerző: Csaba Major. Nem áll kapcsolatban a KRÉTA üzemeltetőjével.

## Mit tud?

- Gyermekenként két helyi HA-naptár: a havi nézetben egy megnyitható egész napos **Napi órarend** esemény, benne az aznapi órák időrendben, tanár és helyettesítő tanár, valamint számonkérések; a részletes naptár változatlanul elérhető automatizmusoknak. A bizonytalan időpontú számonkérést külön jelöljük. Nem szinkronizál Google Naptárba.
- Fix hétfő–péntek órarend, feloldott ismert tantárgyrövidítések, súlyozott évközi jegy- és százalékátlag. 100% egyszeres, 200% kétszeres, 0% nem számít; hiányzó súly esetén nincs találgatott átlag.
- Házi feladatok, tanévi események, beérkezett üzenetek, folyamatban lévő e-ügyek és fogadóórák. Az üzeneteknél a már olvasott elemek teljes szövege jelenhet meg; az olvasatlanoknál csak a listából kapott előnézet, soha nem jelölünk olvasottnak.
- Magyar, natív masonry elrendezésű KRÉTA dashboard; több külön integrációs bejegyzés esetén gyermekválasztó, egy gyermeknél rejtve. A megfelelő entitásokat a rendszer automatikusan a választott profilhoz rendeli.

## Képernyőképek

A képek kizárólag helyi, fiktív tesztadatokat mutatnak. A telepített integráció nem tartalmaz tesztmódot vagy fiktív gyermekprofilt.

### Iskolai áttekintés

![Iskolai áttekintés, üzenetek és ügyek](docs/screenshots/attekintes.png)

### Heti órarend

![Heti órarend tanárnevekkel és termekkel](docs/screenshots/heti-orarend.png)

<details>
<summary>További nézetek: jegyek, házi feladatok, dolgozatok és tanévi események</summary>

### Tantárgyi összesítés és jegyek

![Tantárgyi összesítés és jegyek](docs/screenshots/jegyek.png)

### Házi feladatok

![Házi feladatok](docs/screenshots/hazi-feladatok.png)

### Bejelentett dolgozatok

![Bejelentett dolgozatok](docs/screenshots/dolgozatok.png)

### Tanévi események

![Tanévi események](docs/screenshots/tanevi-esemenyek.png)

</details>

## Telepítés

1. **HACS (Marketplace):** add hozzá a [KRÉTA tárolót](https://github.com/poli27/Kreta-integracio) egyedi tárolóként, *Integration* kategóriában. Telepítsd az integrációt és indítsd újra a Home Assistantot. Ha az eredeti KRÉTA-integráció már telepítve van, kövesd az alábbi átállási útmutatót.
2. Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → KRÉTA. Új integrációs bejegyzésnél add meg a saját gyermeked intézményazonosítóját és saját KRÉTA-fiókadatait. További gyermeknél új integrációs bejegyzést hozz létre.
3. **Kész.** A KRÉTA menüpont automatikusan megjelenik az oldalsávon, ha a `dashboard-kreta` útvonal még szabad. Az órák és a bejelentett számonkérések a HA saját Naptárában is megjelennek. Ha a böngésző már nyitva volt, töltsd újra az oldalt.

### Átállás az eredeti KRÉTA integrációról

Ha a Marketplace azt jelzi, hogy a `kreta` könyvtár a `majorcs/kreta-homeassistant` tároló tulajdona, a két változat nem telepíthető egymás mellé: ugyanazt a `custom_components/kreta` mappát használják.

1. Készíts Home Assistant biztonsági mentést a konfigurációról.
2. A Marketplace-ben keresd meg az eredeti `majorcs/kreta-homeassistant` tárolót, és távolítsd el annak telepítését. A Home Assistant Eszközök és szolgáltatások oldalán a meglévő KRÉTA-bejegyzést lehetőleg ne töröld, hogy a fiókbeállítások megmaradhassanak.
3. Ha a Marketplace a régi integráció bejegyzéseinek eltávolítását is kéri, a mentés után távolítsd el azokat. Ebben az esetben újra meg kell adnod a KRÉTA-belépési adatokat, és ellenőrizned kell az entitásokat, automatizmusokat.
4. Telepítsd a [poli27/Kreta-integracio](https://github.com/poli27/Kreta-integracio) tárolóból az integrációt, majd indítsd újra a Home Assistantot. Ha a meglévő fiókbeállítás nem maradt meg, add hozzá újra a KRÉTA-integrációt.

A két változat párhuzamos telepítése és a konfiguráció kézi átírása nem szükséges.

### Napi összegző naptár

A HA Naptár havi nézetében gyermekenként, tanítási naponként egyetlen megnyitható esemény jelenik meg. Az eseményre kattintva időrendben olvasható az órarend, a tanár és a számonkérés. A címet a Napi órarend entitás átnevezésével személyre szabhatod; minden gyermek külön naptárat kap.

Új telepítésben a napi összegző naptár látható alapból, a részletes órarend naptár (régebbi neve: Timetable) pedig rejtett, de **engedélyezve marad**, így automatizmusokból és a `calendar.get_events` művelettel továbbra is lekérdezhető. A KRÉTA heti órarend nézetét ez nem változtatja meg. Frissítéskor a meglévő részletes naptár saját láthatósági beállítását megőrizzük: ha mindkét naptár megjelenik, a HA Naptár bal oldalán vedd ki a pipát a részletes naptár mellől, a napi összegző maradjon kiválasztva. Ha minden böngészőben el szeretnéd rejteni, az entitás beállításában kapcsold ki a láthatóságát, **ne az engedélyezését**.

Hangasszisztens/automatizmus esetén az egyedi tanórák forrása a meglévő részletes naptár (a profil `dashboard_entities.calendar` szerepköre); a `calendar_type: daily_timetable_summary` attribútumú összegző naptárat ne kérdezd le ugyanabban a listában, hogy ne legyen duplázás.

Nem kell fájlt másolni, JavaScript-erőforrást hozzáadni vagy az irányítópultot kézzel létrehozni. A gyári, adminisztrátori KRÉTA irányítópult a telepített csomagból tölti be a nézeteket, így frissítéskor sem kell kézzel másolni. A nézet nem igényel card-mod vagy más külső frontend bővítményt.

### Meglévő vagy egyedi irányítópult

A már létező `dashboard-kreta` irányítópultot az integráció **nem írja felül és nem törli**. Ha azt korábban kézzel telepítetted, továbbra is használhatod a meglévő erőforrásával; ilyenkor az integráció nem tölti be automatikusan az új kártyamodult, nehogy felülírja a korábbi kártyák működését. Az automatikus, csomagolt irányítópult nem szerkeszthető a grafikus szerkesztővel.

Az automatikus regisztráció a HA 2026.2.3 tesztelt Lovelace működését használja; a 2026.12.4 forrásában is ellenőrzött az API-alak. Ha egy későbbi HA-verzió megváltoztatja a Lovelace belső regisztrációját, vagy az automatikus panel nem jelenik meg, a szenzorok és a naptárak akkor is működhetnek. Ilyenkor szabad útvonalon a támogatott YAML-beállítás használható, fájlmásolás nélkül:

```yaml
lovelace:
  dashboards:
    dashboard-kreta:
      mode: yaml
      title: KRÉTA
      icon: mdi:school
      show_in_sidebar: true
      require_admin: true
      filename: custom_components/kreta/frontend/dashboard.yaml
```

A meglévő `lovelace` beállításokat ne írd felül. Ha a JavaScript modul nem töltődik be automatikusan, a beépített erőforrás URL-je `/kreta_static/kreta-dashboard.js` (JavaScript modul), amennyiben a statikus útvonal regisztrálása sikerült. Ha foglalt a `dashboard-kreta` útvonal, először a meglévő irányítópultot ellenőrizd, ne hozz létre másolatot.

Régi telepítésben esetleg kézzel kell engedélyezni a korábban tiltott Órarend (JSON), Jegyek (JSON), Házi feladatok (JSON) és Tanév rendje (JSON) szenzorokat, gyermekenként. Egyedi entitásnevek átírására nincs szükség.

### Nyelv és előretekintés

Magyar nyelvű HA-ban a beállítófelület, az entitások, a mértékegységek és az állapotjelzések magyarul jelennek meg. Az entity_id-k, a nyers gépi állapotértékek és a saját entitásnevek változatlanok. Más nyelvnél angol integrációs fordítás az alapértelmezett; a KRÉTA-tól érkező tartalom eredeti nyelvén látható.

Az 1–4 hetes órarend-előretekintés beállítható. A házi feladatokat a KRÉTA 3 hetes kéréskorlátja miatt szükség esetén több részletben kérjük le. Nem teljes vagy sikertelen lekérdezésnél nem jelenítünk meg megtévesztő nulla feladatot; az órarend és jegyek továbbra is elérhetők, kivéve hitelesítési hiba esetén. A szerver dátumszűrésének jelentését (feladás/határidő) nem változtatjuk meg.

A HA frontend nélküli telepítéseiben az adatlekérés továbbra is működik. Az irányítópult regisztrációja nem ír `.storage` fájlokat.

## Adatvédelem és korlátok

A KRÉTA adatlekérése olvasó. A bejelentkezési/tokenfrissítési protokoll változatlan; üzenetjelölést, ügyintézést vagy fogadóóra-foglalást nem végzünk. A nézet saját HA-jogosultságait kell megfelelően beállítani, mert a futó HA rendszerben a saját gyermek adatai megjelennek. Az üzenet- és ügyrészletek, illetve a nagy JSON-attribútumok nem kerülnek a Recorder előzményekbe. A profil állapotának (név) vagy naptári adatoknak az előzményeit külön Recorder-szűréssel is kizárhatod. A hiányzó vagy hibás API-adatot hibaként jelöljük, nem nullaként. A fogadóóra API időszakos 400 hibánál szűrő nélküli GET-et használ; a visszaadott adatok nem feltétlenül fedik le az egész tanévet. A KRÉTA nem hivatalos API-ja változhat.

## Licenc

MIT – a teljes eredeti licenc és szerzői jogi közlemény a LICENSE fájlban maradt. Az eredeti projekt és a KRÉTA védjegyek a jogosultjaikhoz tartoznak.

## Jogi megjegyzés

Ez a projekt közösségi, nem hivatalos megoldás. A Kreta név, a Kreta rendszer, valamint a kapcsolódó védjegyek és szolgáltatások a jogos tulajdonosaikhoz tartoznak. A projekt célja kizárólag a végfelhasználói integráció és az otthoni automatizálási felhasználás támogatása.
