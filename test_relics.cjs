// Run with node test_relics.cjs. Exercise the same client functions used in the bag.
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/game.html','utf8');
const py=fs.readFileSync(__dirname+'/multiplayer.py','utf8');
const areas=['prism',...py.match(/^REALMS = .+$/m)[0].matchAll(/'([^']+)'/g)].map(v=>typeof v==='string'?v:v[1]);
function section(start,end){
 const a=html.indexOf(start),b=html.indexOf(end,a+1);
 assert(a>=0&&b>a);
 return html.slice(a,b)
}
const check=vm.runInNewContext(`
const worlds=[],guns=Array.from({length:18},()=>({range:6}));
const ROCK=13,SPADE=14,AXE=15,BLADE=16,crew=[{id:1,name:'Test'}],me=1;
const localStorage={getItem(k){return this[k]},setItem(k,v){this[k]=v}};
let slot=0,loadout=[4,1,11],weapon=4,playing=true,collection=[];
function remember(){} function quick(){} function activate(i){slot=i;weapon=loadout[i]}
${section('function variantKey()', 'function renderFinds(')}
${section('function assignTool(', 'function drawFinds(')}
((areas,assert)=>{
 const names=new Set();
 for(let day=21000;day<21030;day++){
  const relics=areas.flatMap((area,i)=>[0,1,2].map(n=>treasure(area,day*100+7+3*i+n)));
  const unique=fn=>assert.equal(new Set(relics.map(fn)).size,57);
  unique(g=>g.name.split(' · ')[0]);
  unique(g=>g.desc);
  unique(g=>JSON.stringify(g.design===2?[g.pattern,g.petals]:outlines[g.area][g.design]));
  for(const g of relics){
   assert(!names.has(g.name));names.add(g.name)
  }
  if(day===21000){
   collection=relics.map(g=>[g.area,g.kind,1]);
   const same=relics.filter(g=>g.id===4).slice(0,3);
   same.forEach((g,i)=>{activate(i);assignTool(g.id,g)});
   variants.fill(null);restoreVariants();
   same.forEach((g,i)=>{activate(i);assert(sameDrop(activeVariant(),g))});
   assignTool(4,same[0]);
   assert(sameDrop(variants[0],same[2])&&sameDrop(variants[2],same[0]));
   assignTool(4);
   assert(!variants[2]&&sameDrop(variants[0],same[2]))
  }
 }
 const legacy=expandStacks([['forest',0,6],['forest',1,4]]);
 assert.equal(new Set(legacy.map(([a,k])=>treasure(a,k).name)).size,10);

})`);
check(areas,assert);
console.log('OK: 19 portals, 57 unique daily designs and ability sets, loadout and legacy copies');
