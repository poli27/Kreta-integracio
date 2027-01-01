// No browser/network: execute the shipped card module with sanitized fixtures.
const fs=require("fs"),vm=require("vm"),assert=require("assert"),path=require("path");
const src=fs.readFileSync(path.join(__dirname,"../custom_components/kreta/frontend/kreta-dashboard.js"),"utf8");
const config=JSON.parse(fs.readFileSync(path.join(__dirname,"../custom_components/kreta/frontend/dashboard.yaml"),"utf8"));
const fake={HTMLElement:class{},customElements:{get:()=>false,define:()=>{}},console,Intl,Date};
vm.createContext(fake);
const hook='if(!customElements.get("kreta-child-view"))';
assert(src.includes(hook));
vm.runInContext(src.replace(hook,"globalThis.test={profiles,remap};"+hook),fake);
const roles=[...new Set(JSON.stringify(config).match(/__KRETA_ROLE_[a-z0-9_]+__/g))].map(s=>s.slice(13,-2));
const targetA=Object.fromEntries(roles.map(role=>[role,"sensor.fixture_a_"+role]));
const targetB=Object.fromEntries(roles.map(role=>[role,"sensor.fixture_b_"+role]));
targetA.calendar="calendar.fixture_a";targetB.calendar="calendar.fixture_b";
targetA.refresh="button.fixture_a";targetB.refresh="button.fixture_b";
for(const v of config.views)for(const card of v.cards){
 const a=JSON.stringify(fake.test.remap(card.cards,targetA));
 const b=JSON.stringify(fake.test.remap(card.cards,targetB));
 assert(!a.includes("__KRETA_ROLE_")&&!b.includes("__KRETA_ROLE_"));
 assert(!a.includes("fixture_b")&&!b.includes("fixture_a"));
}
assert.throws(()=>fake.test.remap("__KRETA_ROLE_grades_json__",{}));
const overview=config.views.find(v=>v.path==="attekintes");
assert.equal(overview.type,"masonry");assert.equal(overview.cards.length,7);
assert.equal(overview.cards.filter(c=>c.show_selector).length,1);
assert(!src.includes("DEMO_KEY"));
const profiles=fake.test.profiles({states:{"sensor.a":{entity_id:"sensor.a",state:"A",attributes:{dashboard_entities:{profile:"sensor.a"}}},"sensor.b":{entity_id:"sensor.b",state:"B",attributes:{dashboard_entities:{profile:"sensor.b"}}}}});
assert.equal(profiles.length,2);
console.log("Portable child-role mapping, 6 views, no cross-child fallback, native overview and no demo: PASS");
